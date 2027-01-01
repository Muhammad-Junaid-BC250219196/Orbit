(()=>{
  const form=document.querySelector('#motion'), voice=form.elements.voice;
  const status=document.querySelector('#motion-status'),button=form.querySelector('button');
  if(voice){
    const update=()=>document.querySelector('#audio-choice').hidden=voice.value!=='custom';
    voice.onchange=update; update();
  }
  async function wav(file) {
    if(!file || file.size>20000000) throw Error('Choose a recording under 20 MB.');
    const ctx=new OfflineAudioContext(1,1,22050);
    const audio=await ctx.decodeAudioData(await file.arrayBuffer());
    const scenes=form.elements.script.value.split('\n').filter(s=>s.trim()).length;
    if(audio.duration>45 || audio.duration<scenes*1.5) throw Error('Use at least 1.5 seconds per scene and at most 45 seconds total.');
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
    e.preventDefault();button.disabled=true;form.style.opacity='1';
    status.textContent='Rendering… Keep this page open.';
    try {
      if(voice?.value==='custom'){
        const track=document.querySelector('#track'), data=new DataTransfer();
        data.items.add(await wav(track.files[0]));
        track.files=data.files;track.name='recording';
      }
      HTMLFormElement.prototype.submit.call(form);
    }catch(error){status.textContent=error.message;button.disabled=false;}
  });
})();
