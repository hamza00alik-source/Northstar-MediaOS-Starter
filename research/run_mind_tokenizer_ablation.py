"""Matched byte-vs-BPE tokenizer experiment on the three approved sources.

BPE merges are learned only from each fold's training split. The same held-out
source, seeds, training steps, model dimensions, context length and optimizer
are used for both tokenizers. Scores are normalized as nats per original byte.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, statistics, tempfile
from collections import Counter
from pathlib import Path
import torch
from torch.nn import functional as F
try:
    from .northstar_mind import MindConfig, NorthstarMind
    from .run_mind_recipe_sweep import approved_sources, write_fold
except ImportError:
    from northstar_mind import MindConfig, NorthstarMind
    from run_mind_recipe_sweep import approved_sources, write_fold

PROMPTS = [
 ("product_story_001", "Write a 20-second product story about Pakistani pink salt. Use only these facts: it is pink salt from Pakistan. Do not invent health benefits, certifications, awards, or statistics. Include a hook and a clear ending."),
 ("video_script_002", "Create a concise 20-second vertical video script about a Pakistani-made product. Separate the opening hook, visual direction, narration, and closing line. Do not invent product facts."),
 ("buyer_message_003", "Write a professional first message to an international buyer who is looking for a Pakistani supplier. Ask about product specifications, quantity, destination, and required documents. Do not invent prices or supplier credentials."),
]

class BytePairTokenizer:
    def __init__(self, merges):
        self.merges = list(merges)
        self.pieces = [bytes([i]) for i in range(256)]
        for a,b in self.merges:
            self.pieces.append(self.pieces[a] + self.pieces[b])
    @classmethod
    def train(cls, raw: bytes, target_vocab: int):
        seq = list(raw)
        merges=[]
        while 256 + len(merges) < target_vocab:
            counts=Counter(zip(seq,seq[1:]))
            if not counts: break
            pair,freq=max(counts.items(), key=lambda x:(x[1],-x[0][0],-x[0][1]))
            if freq < 2: break
            new_id=256+len(merges)
            out=[]; i=0
            while i<len(seq):
                if i+1<len(seq) and (seq[i],seq[i+1])==pair:
                    out.append(new_id); i+=2
                else:
                    out.append(seq[i]); i+=1
            merges.append(pair); seq=out
        return cls(merges)
    @property
    def vocab_size(self): return 256+len(self.merges)
    def encode(self, raw: bytes):
        seq=list(raw)
        for merge_index,(a,b) in enumerate(self.merges):
            new_id=256+merge_index; out=[]; i=0
            while i<len(seq):
                if i+1<len(seq) and seq[i]==a and seq[i+1]==b:
                    out.append(new_id); i+=2
                else:
                    out.append(seq[i]); i+=1
            seq=out
        return seq
    def decode(self, ids):
        return b"".join(self.pieces[int(i)] for i in ids).decode("utf-8",errors="replace")

def evaluate(model, ids, raw_len, block_size):
    model.eval(); total=0.0; count=0
    with torch.no_grad():
        for start in range(0,len(ids)-1,block_size):
            xids=ids[start:min(start+block_size,len(ids)-1)]
            yids=ids[start+1:min(start+block_size+1,len(ids))]
            if len(xids)<2: continue
            x=torch.tensor(xids,dtype=torch.long).unsqueeze(0)
            y=torch.tensor(yids,dtype=torch.long).unsqueeze(0)
            _,loss=model(x,y); n=x.numel(); total += loss.item()*n; count += n
    return total/raw_len if count else float("inf")

def train_one(train_raw,val_raw,tokenizer,seed,steps,batch_size,block_size,lr):
    torch.manual_seed(seed)
    train_ids=tokenizer.encode(train_raw); val_ids=tokenizer.encode(val_raw)
    if len(train_ids)<=block_size+1 or len(val_ids)<=block_size+1:
        raise ValueError("Tokenized train/validation split too short")
    config=MindConfig(vocab_size=tokenizer.vocab_size,block_size=block_size)
    model=NorthstarMind(config)
    opt=torch.optim.AdamW(model.parameters(),lr=lr)
    best=float("inf"); best_state=None
    source=torch.tensor(train_ids,dtype=torch.long)
    for step in range(1,steps+1):
        model.train()
        ix=torch.randint(len(source)-block_size-1,(batch_size,))
        x=torch.stack([source[i:i+block_size] for i in ix])
        y=torch.stack([source[i+1:i+block_size+1] for i in ix])
        _,loss=model(x,y); opt.zero_grad(set_to_none=True); loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),1.0); opt.step()
        if step==1 or step%100==0 or step==steps:
            val=evaluate(model,val_ids,len(val_raw),block_size)
            if val<best:
                best=val; best_state={k:v.detach().clone() for k,v in model.state_dict().items()}
    model.load_state_dict(best_state); model.eval()
    return model,best,len(train_ids),len(val_ids)

@torch.no_grad()
def generate(model, tokenizer, prompt, max_new=160, seed=42):
    torch.manual_seed(seed)
    ids=tokenizer.encode(prompt.encode("utf-8"))
    if not ids: ids=[32]
    for _ in range(max_new):
        x=torch.tensor(ids[-model.config.block_size:],dtype=torch.long).unsqueeze(0)
        logits,_=model(x); logits=logits[:,-1,:]/0.8
        values,indices=torch.topk(logits,min(40,logits.size(-1)))
        probs=F.softmax(values,dim=-1)
        nxt=indices.gather(-1,torch.multinomial(probs,1))
        ids.append(int(nxt.item()))
    return tokenizer.decode(ids)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--seeds",nargs="+",type=int,default=[42,43,44])
    p.add_argument("--steps",type=int,default=600)
    p.add_argument("--batch-size",type=int,default=4)
    p.add_argument("--block-size",type=int,default=64)
    p.add_argument("--learning-rate",type=float,default=0.002)
    p.add_argument("--bpe-vocab-size",type=int,default=320)
    p.add_argument("--output-dir",type=Path,default=Path("research/benchmark-results/tokenizer-ablation"))
    a=p.parse_args()
    if not a.seeds or len(set(a.seeds))!=len(a.seeds) or a.steps<1 or a.batch_size<1 or a.block_size<8 or a.bpe_vocab_size<=256:
        p.error("Invalid experiment configuration")
    sources=approved_sources(Path("research/dataset/corpus_manifest.csv"),Path("research/dataset/candidates"))
    a.output_dir.mkdir(parents=True,exist_ok=True)
    results=[]; generations=[]
    with tempfile.TemporaryDirectory(prefix="northstar-tokenizer-") as tmp:
        root=Path(tmp)
        for fold,evaluation_id in enumerate(sources):
            work=root/f"fold-{fold+1}"; work.mkdir()
            train_path,val_path,eval_path,train_ids=write_fold(sources,evaluation_id,work)
            train_raw=train_path.read_bytes(); val_raw=val_path.read_bytes(); eval_raw=eval_path.read_bytes()
            bpe=BytePairTokenizer.train(train_raw,a.bpe_vocab_size)
            for seed in a.seeds:
                for kind,tokenizer in [("byte",BytePairTokenizer([])),("bpe",bpe)]:
                    model,best_val,train_tokens,val_tokens=train_one(
                        train_raw,val_raw,tokenizer,seed,a.steps,a.batch_size,a.block_size,a.learning_rate)
                    eval_ids=tokenizer.encode(eval_raw)
                    score=evaluate(model,eval_ids,len(eval_raw),a.block_size)
                    row={"fold":fold+1,"evaluation_source_id":evaluation_id,
                         "training_source_ids":train_ids,"seed":seed,"tokenizer":kind,
                         "vocab_size":tokenizer.vocab_size,"block_size":a.block_size,
                         "steps":a.steps,"learning_rate":a.learning_rate,
                         "train_tokens":train_tokens,"validation_tokens":val_tokens,
                         "heldout_tokens":len(eval_ids),"heldout_bytes":len(eval_raw),
                         "validation_nats_per_byte":best_val,"heldout_nats_per_byte":score,
                         "train_sha256":hashlib.sha256(train_raw).hexdigest(),
                         "heldout_sha256":hashlib.sha256(eval_raw).hexdigest()}
                    results.append(row)
                    if kind=="bpe":
                        for pid,prompt in PROMPTS:
                            generations.append({"fold":fold+1,"seed":seed,"prompt_id":pid,
                                "tokenizer":"bpe","vocab_size":tokenizer.vocab_size,
                                "prompt":prompt,"output":generate(model,tokenizer,prompt,seed=seed+len(generations))})
    csvpath=a.output_dir/"tokenizer_ablation_results.csv"
    with csvpath.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(results[0])); w.writeheader(); w.writerows(results)
    (a.output_dir/"bpe_generation_samples.jsonl").write_text(
        "".join(json.dumps(x,ensure_ascii=False)+"\n" for x in generations),encoding="utf-8")
    grouped={}
    for r in results: grouped.setdefault(r["tokenizer"],[]).append(r["heldout_nats_per_byte"])
    summary={"experiment":"matched byte-level vs training-only BPE tokenizer",
      "device":"CPU","runs":len(results),"generation_samples":len(generations),
      "approved_sources":list(sources),"configuration":{"seeds":a.seeds,"steps":a.steps,
      "batch_size":a.batch_size,"block_size":a.block_size,"learning_rate":a.learning_rate,
      "bpe_target_vocab_size":a.bpe_vocab_size},
      "mean_heldout_nats_per_byte":{k:statistics.fmean(v) for k,v in grouped.items()},
      "mean_gap_bpe_minus_byte":statistics.fmean(
       [r["heldout_nats_per_byte"] for r in results if r["tokenizer"]=="bpe"])-
       statistics.fmean([r["heldout_nats_per_byte"] for r in results if r["tokenizer"]=="byte"]),
      "interpretation":"Lower nats per original byte is better. This is a small-corpus research ablation, not a language-quality or production-readiness claim.",
      "training_data_policy":"Only the three approved, hash-verified internal Northstar documents."}
    (a.output_dir/"tokenizer_ablation_summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2))
if __name__=="__main__": main()
