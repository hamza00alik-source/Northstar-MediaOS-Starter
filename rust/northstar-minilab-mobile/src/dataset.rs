//! Small tabular feature dataset pipeline used as a stepping stone to media embeddings.
use std::fs;
use std::path::{Path,PathBuf};

const MAX_BYTES:u64=10*1024*1024;
const EPOCHS:usize=300;
#[derive(Clone,Copy)] struct Sample{x:[f32;2],y:usize}
struct Model{w:[[f32;2];2],b:[f32;2]}
impl Model{
 fn predict(&self,x:[f32;2])->usize{
  let a=self.b[0]+self.w[0][0]*x[0]+self.w[0][1]*x[1];
  let b=self.b[1]+self.w[1][0]*x[0]+self.w[1][1]*x[1]; if b>a{1}else{0}
 }
 fn encode(&self)->String{format!("NORTHSTAR_MINILAB_V1\n{:.9}\n{:.9}\n{:.9}\n{:.9}\n{:.9}\n{:.9}\n",self.w[0][0],self.w[0][1],self.w[1][0],self.w[1][1],self.b[0],self.b[1])}
 fn decode(s:&str)->Result<Self,String>{
  let mut it=s.lines(); if it.next()!=Some("NORTHSTAR_MINILAB_V1"){return Err("Checkpoint version is invalid".into())}
  let mut v=Vec::new(); for x in it{let n:f32=x.parse().map_err(|_|"Invalid checkpoint number")?;if !n.is_finite(){return Err("Non-finite checkpoint value".into())}v.push(n)}
  if v.len()!=6{return Err("Incomplete checkpoint".into())}
  Ok(Self{w:[[v[0],v[1]],[v[2],v[3]]],b:[v[4],v[5]]})
 }
}
fn parse(path:&Path)->Result<Vec<Sample>,String>{
 let meta=fs::metadata(path).map_err(|e|format!("Cannot read dataset: {e}"))?;
 if meta.len()>MAX_BYTES{return Err("CSV exceeds 10 MB".into())}
 let raw=fs::read_to_string(path).map_err(|_|"Dataset must be UTF-8 CSV")?;
 let mut lines=raw.lines();
 let first=lines.next().unwrap_or("").trim().trim_start_matches('\u{feff}');
 let canonical=first=="x1,x2,label";
 let all_lines:Vec<&str>=if canonical{lines.collect()}else{std::iter::once(first).chain(lines).collect()};
 let mut rows=Vec::new();
 for (i,l) in all_lines.into_iter().enumerate(){if l.trim().is_empty(){continue} if rows.len()>=20_000{return Err("CSV exceeds the 20,000-row mobile training limit".into())}
  let c:Vec<_>=l.split(',').collect();
  let (x_col,z_col,y_col)=if canonical{(0,1,2)}else if c.len()==5{(0,1,4)}else{return Err(format!("Expected x1,x2,label CSV or five-column UCI banknote rows at row {}",i+1))};
  let x:f32=c[x_col].trim().parse().map_err(|_|format!("Invalid first feature in row {}",i+1))?;
  let z:f32=c[z_col].trim().parse().map_err(|_|format!("Invalid second feature in row {}",i+1))?;
  let y:usize=c[y_col].trim().parse().map_err(|_|format!("Invalid binary label in row {}",i+1))?;
  if !x.is_finite()||!z.is_finite()||y>1{return Err(format!("Invalid feature or label in row {}",i+2))}
  rows.push(Sample{x:[x,z],y});
 }
 if rows.len()<12{return Err("At least 12 data rows are required".into())}
 for c in 0..2{if rows.iter().filter(|s|s.y==c).count()<4{return Err("Each class needs at least four examples".into())}}
 Ok(rows)
}
fn split(rows:&[Sample])->(Vec<Sample>,Vec<Sample>,Vec<Sample>){
 let(mut tr,mut va,mut te)=(Vec::new(),Vec::new(),Vec::new());
 for class in 0..2{
  let mut g:Vec<_>=rows.iter().copied().filter(|s|s.y==class).collect();
  let mut seed=0x9E3779B97F4A7C15_u64^(class as u64);
  for i in (1..g.len()).rev(){seed^=seed<<13;seed^=seed>>7;seed^=seed<<17;g.swap(i,(seed as usize)%(i+1))}
  let n=g.len();let nt=(n/5).max(1);let nv=(n/5).max(1);
  for(i,s)in g.into_iter().enumerate(){if i<nt{te.push(s)}else if i<nt+nv{va.push(s)}else{tr.push(s)}}
 }
 (tr,va,te)
}
fn fit(rows:&[Sample])->Model{
 let mut m=Model{w:[[0.0;2];2],b:[0.0;2]};
 for _ in 0..EPOCHS{
  let(mut gw,mut gb)=([[0.0_f32;2];2],[0.0_f32;2]);
  for s in rows{
   let z=[m.b[0]+m.w[0][0]*s.x[0]+m.w[0][1]*s.x[1],m.b[1]+m.w[1][0]*s.x[0]+m.w[1][1]*s.x[1]];
   let mx=z[0].max(z[1]);let e=[(z[0]-mx).exp(),(z[1]-mx).exp()];let sum=e[0]+e[1];
   let err=[e[0]/sum-if s.y==0{1.0}else{0.0},e[1]/sum-if s.y==1{1.0}else{0.0}];
   for c in 0..2{gb[c]+=err[c];for f in 0..2{gw[c][f]+=err[c]*s.x[f]}}
  }
  for c in 0..2{m.b[c]-=0.06*gb[c]/rows.len() as f32;for f in 0..2{m.w[c][f]-=0.06*gw[c][f]/rows.len() as f32}}
 }
 m
}
fn accuracy(m:&Model,rows:&[Sample])->f32{if rows.is_empty(){return 0.0}rows.iter().filter(|s|m.predict(s.x)==s.y).count() as f32/rows.len() as f32}
fn save(path:&Path,m:&Model)->Result<(),String>{
 let parent=path.parent().ok_or("Invalid checkpoint path")?;fs::create_dir_all(parent).map_err(|e|e.to_string())?;
 let mut tmp=PathBuf::from(path);tmp.set_extension("tmp");fs::write(&tmp,m.encode()).map_err(|e|e.to_string())?;fs::rename(tmp,path).map_err(|e|e.to_string())
}
pub fn train_csv(csv:&Path,checkpoint:&Path)->Result<String,String>{
 let rows=parse(csv)?;let(tr,va,te)=split(&rows);let model=fit(&tr);
 let train=accuracy(&model,&tr);let val=accuracy(&model,&va);let test=accuracy(&model,&te);
 save(checkpoint,&model)?;let restored=Model::decode(&fs::read_to_string(checkpoint).map_err(|e|e.to_string())?)?;
 let reloaded=accuracy(&restored,&te);
 Ok(format!("Dataset trained · {} rows · train/validation/test {}/{}/{} · {} epochs · train {:.1}% · validation {:.1}% · held-out test {:.1}% · reloaded checkpoint test {:.1}% · saved privately",rows.len(),tr.len(),va.len(),te.len(),EPOCHS,train*100.0,val*100.0,test*100.0,reloaded*100.0))
}
#[cfg(test)] mod tests{
 use super::*;
 #[test]fn validates_split_train_and_checkpoint(){
  let p=std::env::temp_dir().join(format!("northstar-csv-{}.csv",std::process::id()));
  let mut s=String::from("x1,x2,label\n");for i in 0..40{let y=i%2;let x=if y==0{-1.0}else{1.0};s.push_str(&format!("{x},{x},{y}\n"))}
  fs::write(&p,s).unwrap();let rows=parse(&p).unwrap();let(a,b,c)=split(&rows);assert_eq!(a.len()+b.len()+c.len(),40);
  let ck=p.with_extension("chk");let result=train_csv(&p,&ck).unwrap();assert!(result.contains("held-out test"));
  assert!(Model::decode(&fs::read_to_string(&ck).unwrap()).is_ok());let _=fs::remove_file(p);let _=fs::remove_file(ck);
 }
 #[test]fn rejects_wrong_header(){let p=std::env::temp_dir().join(format!("northstar-bad-{}.csv",std::process::id()));fs::write(&p,"a,b,c\n1,2,0").unwrap();assert!(parse(&p).is_err());let _=fs::remove_file(p);}
 #[test]fn accepts_uci_banknote_five_column_rows(){
  let p=std::env::temp_dir().join(format!("northstar-uci-banknote-{}.txt",std::process::id()));
  let mut data=String::new();
  for i in 0..40{let y=i%2;let f=if y==0{-1.0}else{1.0};data.push_str(&format!("{f},{f},0.2,0.1,{y}\n"))}
  fs::write(&p,data).unwrap();let rows=parse(&p).unwrap();assert_eq!(rows.len(),40);
  let _=fs::remove_file(p);
 }
}
