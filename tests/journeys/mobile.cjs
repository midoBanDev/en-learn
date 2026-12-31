const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const path = require("node:path");

fs.mkdirSync(".tmp/verify",{recursive:true});
const out = fs.mkdtempSync(".tmp/verify/mobile-");
let server, url, browser;
async function start(guests=false) {
  server = spawn(process.env.PYTHON || "python", ["-B","-m","src.server","--port","0","--db",path.join(out,"test.db"),...(guests?["--guests"]:[])], {stdio:["ignore","pipe","inherit"]});
  url = await Promise.race([once(server.stdout,"data").then(([buf])=>String(buf).trim()),
      once(server,"exit").then(()=>{throw Error("서버 시작 실패")})]);
}
async function stop(){
  if(server?.exitCode===null && !server.killed){
    const exit=once(server,"exit");
    server.kill();
    await exit;
  }
}
async function main(){
  await start();
  browser=await chromium.launch({channel:"chrome",args:["--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream"]});
  const errors=[];
  const page=await browser.newPage();
  page.setDefaultTimeout(4500);
  page.on("pageerror", e=>errors.push(String(e)));
  page.on("requestfailed",r=>{if(!r.url().startsWith("blob:")) errors.push(r.url())});
  const click=name=>page.getByRole("button",{name,exact:true}).first().click();
  const visible=txt=>page.getByText(txt,{exact:true}).first().waitFor();
  const shot=name=>page.screenshot({path:path.join(out,name+".png"), fullPage:true});
  await page.goto(url);
  await visible("오늘의 학습");
  for (const width of [1280,430,360]){
    await page.setViewportSize({width,height:820});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await shot("home"+width);
  }
  await click("학습 시작하기");
  await click("Tom");
  await visible("다시 생각해 보세요");
  await shot("incorrect");
  await click("music");
  await visible("정답이에요!");
  await click("홈");
  await visible("품사와 문장 성분");
  await click("학습 이어하기");
  await click("slowly");
  await click("다음 문제");
  await click("a chef");
  await click("홈");
  await visible("명사");
  await click("표현");
  await click("단어 10개");
  await visible("run");
  await click("뜻 확인하기");
  await page.route("**/api/change",async route=>{
    const response=await route.fetch();
    await new Promise(resolve=>setTimeout(resolve,400));
    await route.fulfill({response});
  });
  await click("다시 볼래요");
  await click("홈");
  await visible("오늘의 학습");
  await page.unroute("**/api/change");
  await click("표현");
  await click("숙어 3개");
  await click("뜻 확인하기");
  await click("외웠어요");
  await click("사전");
  const search = page.getByRole("searchbox");
  await search.fill(" RUN ");
  await page.route("**/api/search",async route=>{
    const data=await (await page.request.get(url+"/api/data")).json();
    await route.fulfill({json:{items:[...data.words.run,{meaning:"외부 뜻",wiki:true,en:"",ko:""}],failed:false}});
  });
  await click("검색");
  await visible("외부 뜻");
  await shot("search");
  await click("운영하다 저장");
  await visible("내 단어장에 저장했어요");
  await click("외부 뜻 저장");
  await page.getByRole("button",{name:"외부 뜻 저장 취소"}).waitFor();
  await click("내 단어장");
  await visible("운영하다");
  assert.equal(await page.getByText("달리다",{exact:true}).count(),0);
  await click("홈");
  await page.route("**/api/change",route=>route.fulfill({status:503,json:{}}));
  await click("학습 이어하기");
  await click("chairs");
  await visible("저장하지 못했어요. 다시 시도해 주세요.");
  await page.unroute("**/api/change");
  await click("chairs");
  await click("다음 문제");
  await click("an");
  await click("다음 문제");
  await click("much");
  await visible("정답이에요!");
  await click("홈");
  await page.addInitScript(()=>{
    window.streams=[];
    const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia=async opts=>{
      const stream=await original(opts);
      window.streams.push(stream);
      return stream;
    };
  });
  await page.reload();
  await click("따라 말하기");
  await click("녹음 시작");
  await visible("녹음 중");
  await page.waitForTimeout(700);
  await click("녹음 끝내기");
  await click("내 목소리 듣기");
  await page.waitForFunction(()=>document.querySelector("audio")?.currentTime>0);
  await click("다시 녹음");
  await visible("녹음 중");
  await click("닫기");
  assert(await page.evaluate(()=>streams.length===2 && streams.every(s=>!s.active) && !document.querySelector("audio")));
  await page.evaluate(()=>navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException("","NotAllowedError")});
  await click("따라 말하기");
  await click("녹음 시작");
  await page.getByText(/마이크 권한/).waitFor();
  await click("닫기");
  await page.evaluate(()=>{
    window.said=[];
    speechSynthesis.getVoices=()=>[{lang:"ko-KR"}];
    speechSynthesis.speak=u=>said.push(u.text);
    speechSynthesis.cancel=()=>said.push("stop");
  });
  await click("표현");
  await click("숙어 3개");
  await click("표현 듣기");
  await page.getByText(/영어 음성 설정/).waitFor();
  await page.evaluate(()=>{
    Object.defineProperty(window,"SpeechSynthesisUtterance",{value:class{constructor(text){this.text=text}}});
    speechSynthesis.getVoices=()=>[{lang:"en-GB",localService:true},{lang:"en-US"}];
    speechSynthesis.speak=u=>{said.push(u.text);window.voice=u.voice.lang};
  });
  await click("표현 듣기");
  assert.equal(await page.evaluate(()=>window.voice),"en-US");
  await click("뜻 확인하기");
  await click("예문 듣기");
  assert(await page.evaluate(()=>said.filter(s=>s!=="stop").length===2 && said.at(-2)==="stop"));
  // Exercise playback with a generated silent WAV in the isolated browser.
  const sample=await browser.newPage();
  const wav=Buffer.alloc(16044,0);
  wav.write("RIFF"); wav.writeUInt32LE(wav.length-8,4); wav.write("WAVEfmt ",8);
  wav.writeUInt32LE(16,16); wav.writeUInt16LE(1,20); wav.writeUInt16LE(1,22);
  wav.writeUInt32LE(8000,24); wav.writeUInt32LE(16000,28);
  wav.writeUInt16LE(2,32); wav.writeUInt16LE(16,34); wav.write("data",36); wav.writeUInt32LE(16000,40);
  await sample.route("**/api/data",async route=>{
    const payload=await (await route.fetch()).json();
    payload.clips={"I wake up at six.":"/voice/test.mp3"};
    await route.fulfill({json:payload});
  });
  await sample.route("**/voice/test.mp3",r=>r.fulfill({body:wav,contentType:"audio/wav"}));
  await sample.addInitScript(()=>{
    const AudioCtor=window.Audio;
    window.players=[];
    window.Audio=function(url){
      const el=new AudioCtor(url);
      players.push(el);
      return el;
    };
    speechSynthesis.getVoices=()=>[{lang:"ko-KR"}];
  });
  await sample.goto(url);
  const listen=sample.getByRole("button",{name:"듣기",exact:true});
  await listen.click();
  await sample.waitForFunction(()=>players[0]?.currentTime>0);
  await listen.click();
  await sample.waitForFunction(()=>players[1]?.currentTime>0 && players[0].paused);
  await sample.route("**/voice/test.mp3",r=>r.fulfill({status:404}));
  await listen.click();
  await sample.getByText(/영어 음성 설정/).waitFor({timeout:5000});
  await sample.close();
  await stop();
  await start();
  const other=await browser.newPage();
  await other.goto(url);
  await other.getByText("형용사",{exact:true}).waitFor({timeout:4000});
  const state=(await (await other.request.get(url+"/api/data")).json()).state;
  assert.deepEqual(state.review,["run"]);
  assert.deepEqual(state.done,["wake up"]);
  assert.deepEqual(state.saved.map(x=>x.meaning),["외부 뜻","운영하다"]);
  assert.deepEqual(errors,[]);
  await stop();
  await start(true);
  // Chromium permits Secure cookies on loopback. Two profiles must never share a lesson.
  const first=await browser.newPage({viewport:{width:390,height:820}});
  const second=await browser.newPage({viewport:{width:390,height:820}});
  for(const p of [first,second]){
    p.setDefaultTimeout(7000);
    await p.goto(url);
    await p.getByRole("button",{name:"학습 시작하기"}).waitFor();
  }
  await first.getByRole("button",{name:"학습 시작하기"}).click();
  await first.getByRole("button",{name:"music",exact:true}).click();
  await first.getByText("정답이에요!",{exact:true}).waitFor();
  assert.equal(await first.evaluate(()=>document.cookie.includes("__Host-enlearn")),false);
  await stop();
  await start(true);
  await first.goto(url);
  await second.goto(url);
  await first.getByRole("button",{name:"학습 이어하기"}).waitFor();
  await second.getByRole("button",{name:"학습 시작하기"}).waitFor();
  await first.context().clearCookies();
  await first.reload();
  await first.getByRole("button",{name:"학습 시작하기"}).waitFor();
  console.log("모바일 흐름 통과",out);
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{await browser?.close();await stop()});
