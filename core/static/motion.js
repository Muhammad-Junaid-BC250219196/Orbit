(()=>{
  const form=document.querySelector('#motion'), voice=form.elements.voice;
  const status=document.querySelector('#motion-status'),button=form.querySelector('button[type=submit]');
  const listen=document.querySelector('#listen'), player=document.querySelector('#listen-player');
  const neural=()=>['af_heart','am_michael'].includes(voice?.value);
  let worker, saved, previewURL;
  function busy(on){
    button.disabled=on;
    if(voice){mic.disabled=on;listen.disabled=on; voice.disabled=on;}
    form.elements.script.readOnly=on;
  }
  async function narrate(){
    const lines=form.elements.script.value.split('\n').map(x=>x.trim()).filter(Boolean);
    if(!lines.length || lines.length>6 || lines.some(x=>x.length>200))
      throw Error('Enter 1–6 lines of up to 200 characters each.');
    const key=JSON.stringify([voice.value,lines]);
    if(saved?.key===key) return saved.file;
    status.textContent='Starting on-device narration…';
    worker ||= new Worker('/static/voice/worker.js',{type:'module'});
    const samples=await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{worker.terminate(); worker=null; reject(Error('Voice generation timed out. Try fewer scenes or use a recording.'));}, 240000);
      worker.onerror=()=>{clearTimeout(timer);worker.terminate(); worker=null; reject(Error('Voice engine unavailable. Try a recording.'));};
      worker.onmessage=({data})=>{
        if(!data.status) clearTimeout(timer);
        if(data.status) status.textContent=data.status;
        else if(data.error) reject(Error(data.error));
        else resolve(data.samples);
      };
      worker.postMessage({lines,voice:voice.value});
    });
    const ctx=new OfflineAudioContext(1,Math.round(samples.length*22050/24000),22050);
    const source=ctx.createBufferSource();
    source.buffer=ctx.createBuffer(1,samples.length,24000);
    source.buffer.copyToChannel(samples,0);source.connect(ctx.destination);source.start();
    const file=encode(await ctx.startRendering());
    saved={key,file};return file;
  }
  const mic=document.querySelector('#mic');
  if(voice){
    const track=document.querySelector('#track'), take=document.querySelector('#take');
    const timer=document.querySelector('#timer');
    let recorder, url, interval;
    function preview(){
      take.pause();
      if(url) URL.revokeObjectURL(url);
      take.hidden=!track.files.length;
      if(!take.hidden) take.src=url=URL.createObjectURL(track.files[0]);
    }
    track.onchange=preview;
    mic.hidden=!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder;
    mic.onclick=async()=>{
      if(recorder?.state==='recording'){recorder.stop();return;}
      mic.disabled=true;
      button.disabled=voice.disabled=track.disabled=true;
      let stream;
      function finish(){
        clearInterval(interval);
        stream?.getTracks().forEach(t=>t.stop());
        mic.textContent='Record voice';
        mic.disabled=button.disabled=voice.disabled=track.disabled=false;
      }
      try{
        take.pause();
        stream=await navigator.mediaDevices.getUserMedia({audio:true});
        recorder=new MediaRecorder(stream);
        const chunks=[];
        recorder.ondataavailable=e=>{if(e.data.size) chunks.push(e.data);};
        recorder.onstop=()=>{
          finish();
          if(!chunks.length){timer.textContent='No audio captured. Try again.';return;}
          const data=new DataTransfer();
          data.items.add(new File(chunks,'take',{type:chunks[0].type}));
          track.files=data.files;
          preview();
          timer.textContent='Listen before rendering or record again.';
        };
        recorder.start();
        mic.disabled=false;
        mic.textContent='Stop recording';
        let left=44;
        timer.textContent='Recording · 44s left';
        interval=setInterval(()=>{
          timer.textContent='Recording · '+(--left)+'s left';
          if(left<=0 && recorder.state==='recording') recorder.stop();
        },1000);
      }catch{
        finish();
        timer.textContent='Allow microphone access or upload audio.';
      }
    };
    const update=()=>{
      document.querySelector('#audio-choice').hidden=voice.value!=='custom';
      document.querySelector('#neural-controls').hidden=!neural();
      player.pause();player.hidden=true;
    };
    voice.onchange=update; form.elements.script.oninput=update; update();
    listen.onclick=async()=>{
      busy(true);
      try{
        const file=await narrate();
        if(previewURL) URL.revokeObjectURL(previewURL);
        player.src=previewURL=URL.createObjectURL(file);player.hidden=false;
        status.textContent='Voice ready. Render to include graphics and transition sounds.';
        await player.play().catch(()=>{});
      }catch(err){status.textContent=err.message;}
      finally{busy(false);}
    };
  }
  async function wav(file) {
    if(!file || file.size>20000000) throw Error('Choose a recording under 20 MB.');
    const ctx=new OfflineAudioContext(1,1,22050);
    const audio=await ctx.decodeAudioData(await file.arrayBuffer());
    const scenes=form.elements.script.value.split('\n').filter(s=>s.trim()).length;
    if(audio.duration>45 || audio.duration<scenes*1.5) throw Error('Use at least 1.5 seconds per scene and at most 45 seconds total.');
    return encode(audio);
  }
  function encode(audio){
    const buffer=new ArrayBuffer(44+audio.length*2), view=new DataView(buffer);
    const tag=(n,s)=>[...s].forEach((c,i)=>view.setUint8(n+i,c.charCodeAt(0)));
    const short=(n,x)=>view.setInt16(n,x,true),long=(n,x)=>view.setUint32(n,x,true);
    tag(0,'RIFF');long(4,buffer.byteLength-8);tag(8,'WAVEfmt ');long(16,16);short(20,1);short(22,1);
    long(24,22050);long(28,44100);short(32,2);short(34,16);tag(36,'data');long(40,buffer.byteLength-44);
    const samples=audio.getChannelData(0);
    samples.forEach((x,i)=>short(44+2*i,Math.max(-1,Math.min(x,1))*32767));
    return new File([buffer],'speech.wav',{type:'audio/wav'});
  }
  form.addEventListener('submit',async e=>{
    e.preventDefault();busy(true);form.style.opacity='1';
    status.textContent='Rendering… Keep this page open.';
    try {
      if(neural() || voice?.value==='custom'){
        const track=document.querySelector('#track'), data=new DataTransfer();
        data.items.add(neural()?await narrate():await wav(track.files[0]));
        track.files=data.files;track.name='recording';
      }
      busy(false);
      if(neural()) voice.value='custom';
      button.disabled=true;
      HTMLFormElement.prototype.submit.call(form);
    }catch(error){status.textContent=error.message;busy(false);}
  });
})();
