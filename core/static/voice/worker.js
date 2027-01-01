// Kokoro.js 1.2.1, Apache 2.0. The bundled runtime loads model weights on demand.
import { KokoroTTS } from './kokoro.web.js';
let engine;
self.onmessage = async ({data:{lines,voice}}) => {
  try {
    engine ||= await KokoroTTS.from_pretrained('onnx-community/Kokoro-82M-v1.0-ONNX',{
      dtype:'q8', device:'wasm', progress_callback(p){
        if (p.status==='progress' && p.total>1000000)
          postMessage({status:'Loading voice model · '+Math.floor(p.progress)+'%'});
      }
    });
    const clips=[];
    for (const line of lines) {
      postMessage({status:'Narrating scene '+(clips.length+1)+' of '+lines.length+'…'});
      const {audio,sampling_rate}=await engine.generate(line,{voice,speed:1.02});
      if (sampling_rate!==24000 || !audio.length) throw Error();
      clips.push(audio);
    }
    const stride=Math.max(4*24000, ...clips.map(x=>x.length+12000));
    if(stride*clips.length>45*24000){
      postMessage({error:'Shorten the longest scene or use fewer scenes. The total including pauses must fit 45 seconds.'});
      return;
    }
    const samples=new Float32Array(stride*clips.length);
    clips.forEach((clip,i)=>samples.set(clip,i*stride+4800));
    postMessage({samples},[samples.buffer]);
  } catch {
    engine=null;
    postMessage({error:'Could not run the neural voice. Check your connection and available memory, or use a recording.'});
  }
};
