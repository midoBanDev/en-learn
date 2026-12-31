const dialog = document.querySelector("dialog");
let timer, stream, recorder, url, epoch = 0;
let active, speaker, voiceTimer, playing, clips={};
export function setClips(values){ clips=values; }
window.speechSynthesis?.getVoices();

export function notify(message) {
  const el = document.querySelector("#notice");
  clearTimeout(timer);
  el.textContent = message;
  el.hidden = false;
  timer = setTimeout(() => el.hidden = true, 3000);
}

function stopVoice() {
  clearTimeout(voiceTimer);
  playing?.pause();
  playing=null;
  speaker = null;
  active?.classList.remove("playing");
  active = null;
  window.speechSynthesis?.cancel();
  dialog.querySelector("audio")?.pause();
}

export function speak(text, button, waited=false) {
  stopVoice();
  if(!waited && Object.hasOwn(clips,text)){
    const clip = playing = new Audio(clips[text]);
    active=button;
    button.classList.add("playing");
    clip.onended=()=>{if(playing===clip) stopVoice();};
    const fallback=()=>{ if(playing===clip) speak(text,button,true); };
    clip.onerror=fallback;
    clip.play().catch(fallback);
    return;
  }
  const synth = window.speechSynthesis;
  const error = () => {
    const message = "영어 음성을 재생할 수 없어요. 기기의 영어 음성 설정을 확인해 주세요.";
    if (dialog.open) dialog.querySelector("p").textContent = message;
    else notify(message);
  };
  if (!synth || !window.SpeechSynthesisUtterance) return error();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-US";
  utterance.rate = .88;
  const voices = synth.getVoices();
  if (!voices.length && !waited) {
    voiceTimer = setTimeout(() => speak(text, button, true), 750);
    return;
  }
  const english = voices.filter(v => /^en([-_]|$)/i.test(v.lang));
  const american = english.filter(v => /^en[-_]US$/i.test(v.lang));
  const voice = american.find(v => v.localService) || american[0] ||
    english.find(v => v.localService) || english[0];
  if (!voice) return error();
  utterance.voice = voice;
  utterance.lang = voice.lang;
  speaker = utterance;
  active = button;
  button.classList.add("playing");
  utterance.onend = utterance.onerror = event => {
    if (speaker !== utterance) return;
    button.classList.remove("playing");
    if (event.type === "error") error();
    speaker = active = null;
  };
  try { synth.speak(utterance); } catch { stopVoice(); error(); }
}

function release() {
  epoch++;
  stopVoice();
  if (recorder?.state === "recording") recorder.stop();
  stream?.getTracks().forEach(t => t.stop());
  if (url) URL.revokeObjectURL(url);
  stream = recorder = url = null;
}

export function closeMedia() {
  release();
  dialog.close();
  dialog.replaceChildren();
}
dialog.oncancel = closeMedia;
window.addEventListener("pagehide", closeMedia);
document.addEventListener("visibilitychange", () => { if (document.hidden) closeMedia(); });

export function practice(text) {
  closeMedia();
  dialog.innerHTML = '<div class="between"><h2>따라 말하기</h2><button aria-label="닫기" class="close">×</button></div>' +
    '<h2 lang="en"></h2><button class="soft">영어 발음 듣기</button><p role="status">녹음은 이 창을 닫으면 사라져요.</p>' +
    '<audio></audio><button class="primary">녹음 시작</button><button class="secondary" hidden>내 목소리 듣기</button>';
  dialog.querySelector("[lang]").textContent = text;
  const [close, listen, record, play] = dialog.querySelectorAll("button");
  const msg = dialog.querySelector("p"), audio = dialog.querySelector("audio");
  close.onclick = closeMedia;
  listen.onclick = () => speak(text, listen);
  play.onclick = () => {
    stopVoice();
    audio.currentTime = 0;
    audio.play().catch(() => msg.textContent = "녹음을 재생하지 못했어요. 다시 녹음해 주세요.");
  };
  dialog.showModal();
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    msg.textContent = !window.isSecureContext ? "녹음은 HTTPS 또는 localhost 주소에서 가능해요. 지금은 소리 내어 읽어 보세요." :
      "이 브라우저는 녹음을 지원하지 않아요. 최신 Chrome이나 Safari에서 열어 주세요.";
    record.hidden = true;
    return;
  }
  record.onclick = async () => {
    if (recorder?.state === "recording") {
      recorder.stop();
      stream.getTracks().forEach(t => t.stop());
      record.disabled = true;
      return;
    }
    release();
    const id = epoch;
    record.disabled = listen.disabled = true;
    play.hidden = true;
    msg.textContent = "마이크 연결 중";
    function fail() {
      if (id !== epoch) return;
      release();
      record.disabled = listen.disabled = false;
      record.textContent = "녹음 시작";
      msg.textContent = "녹음을 시작할 수 없어요. 브라우저의 마이크 권한과 기기 설정을 확인해 주세요.";
    }
    try {
      const input = await navigator.mediaDevices.getUserMedia({audio:true});
      if (id !== epoch) return input.getTracks().forEach(t => t.stop());
      stream = input;
      const chunks = [];
      const rec = recorder = new MediaRecorder(input);
      rec.onerror = fail;
      rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
      rec.onstop = () => {
        input.getTracks().forEach(t => t.stop());
        if (id !== epoch) return;
        if (!chunks.length) return fail();
        audio.src = url = URL.createObjectURL(new Blob(chunks,{type:chunks[0].type || rec.mimeType}));
        record.disabled = listen.disabled = play.hidden = false;
        record.textContent = "다시 녹음";
        msg.textContent = "녹음한 소리와 영어 발음을 비교해 보세요.";
      };
      rec.start();
      record.disabled = false;
      record.textContent = "녹음 끝내기";
      msg.textContent = "녹음 중";
      setTimeout(() => { if (id === epoch && rec.state === "recording") record.click(); }, 30000);
    } catch { fail(); }
  };
}
