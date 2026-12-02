use northstar_core::cpu_worker::{enqueue_cpu_render, run_cpu_render_once};
use northstar_core::queue::QueueRepository;
use serde_json::json;
use std::{env, path::PathBuf};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let output_root=env::args().nth(1).map(PathBuf::from).unwrap_or_else(||PathBuf::from("./northstar-output"));
    std::fs::create_dir_all(&output_root)?;
    let db=output_root.join("northstar-work.sqlite3");
    let mut queue=QueueRepository::open(db)?;
    let payload=json!({
        "output_path":"pink-salt/cpu-queue-sample.mp4",
        "width":640,"height":960,"fps":24,
        "narration_text":"Before it reaches a table, pink rock salt begins beneath Pakistan's Salt Range. At Khewra, rock salt is extracted from natural underground seams. Inside the mine, the rock reveals striking bands of transparent white, pink and red, colours shaped by its geological history. From ancient seabeds to a modern table, every crystal carries a story. Discover Pakistan's pink rock salt.",
        "narration_voice":"en-us",
        "narration_speed":190,
        "caption_lines":[
            "Before it reaches a table, pink rock salt begins beneath Pakistan's Salt Range.",
            "At Khewra, rock salt is extracted from natural underground seams. Inside the mine, bands of white, pink and red reveal its geological history.",
            "From ancient seabeds to a modern table, every crystal carries a story. Discover Pakistan's pink rock salt."
        ],
        "scenes":[
            {"title":"Beneath Pakistan's Salt Range","eyebrow":"NORTHSTAR STUDIOS","duration_seconds":8,"start_rgb":[18,12,22],"end_rgb":[94,48,61],"seed":101},
            {"title":"A spectrum in the stone","eyebrow":"NATURAL MINERAL COLOURS","duration_seconds":8,"start_rgb":[42,25,32],"end_rgb":[190,116,130],"seed":202},
            {"title":"A story in every crystal","eyebrow":"PINK ROCK SALT","duration_seconds":8,"start_rgb":[35,18,24],"end_rgb":[226,176,181],"seed":303}
        ]
    });
    let task=enqueue_cpu_render(&mut queue,payload,"northstar-demo:pink-salt:cpu-v2")?;
    println!("Queued task {} ({})",task.id,task.status);
    let completed=run_cpu_render_once(&mut queue,&output_root)?.ok_or("no CPU render task claimed")?;
    println!("Task {}: {}",completed.id,completed.status);
    println!("Result: {}",completed.result);
    Ok(())
}
