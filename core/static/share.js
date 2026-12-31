// Fetch only the attachment the user selected. A second tap supplies fresh user activation.
if (navigator.share) {
  for (const button of document.querySelectorAll('[data-share]')) {
    const id = button.dataset.share;
    const status = document.getElementById('share-result-' + id);
    const text = document.getElementById('caption-' + id).value;
    const media = button.dataset.media;
    const types = {'image/jpeg':'jpg','image/png':'png','video/mp4':'mp4','image/webp':'webp'};
    let file;
    button.hidden = false;
    button.textContent = media ? 'Prepare media for sharing' : 'Share to app';
    button.onclick = async () => {
      button.disabled = true;
      status.textContent = '';
      try {
        if (media && !file) {
          status.textContent = 'Loading attachment…';
          const response = await fetch(media, {cache:'no-store', redirect:'error'});
          if (!response.ok) throw new Error();
          const blob = await response.blob();
          if (!Object.hasOwn(types, blob.type) || !blob.size) throw new Error();
          const candidate = new File([blob], 'orbit-' + id + '.' + types[blob.type], {type:blob.type});
          if (!navigator.canShare?.({files:[candidate]})) throw new Error();
          file = candidate;
          button.textContent = 'Share to app';
          status.textContent = 'Ready. Tap Share to app and check the caption before posting.';
          return;
        }
        await navigator.share(file ? {text, files:[file]} : {text});
        status.textContent = 'Check the post in your selected app.';
      } catch (error) {
        status.textContent = error.name === 'AbortError' ? 'Sharing cancelled.' :
          'Sharing unavailable. Copy the caption and download any attachment instead.';
      } finally {
        button.disabled = false;
      }
    };
  }
}
