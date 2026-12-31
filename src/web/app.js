import {setClips, speak, practice, closeMedia, notify} from "./media.js";

const main = document.querySelector("main"), nav = document.querySelector("nav");
const paths = {
  home:"M3 10l9-7 9 7v10H15v-6H9v6H3z",
  grammar:"M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  words:"M6 3h14v14M3 7h13v14H3zM7 16l2-5 2 5M8 15h2",
  shelf:"M5 4q0-1 2-1h10q2 0 2 1v17l-7-5-7 5z",
  search:"M16 16l5 5M18 10a8 8 0 1 0-16 0 8 8 0 1 0 16 0",
  arrow:"M9 5l7 7-7 7",back:"M15 5l-7 7 7 7",next:"M4 12h16m-7-7 7 7-7 7",
  sound:"M3 9h4l5-4v14l-5-4H3zM16 8q4 4 0 8m3-11q7 7 0 14",
  mic:"M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v4",
  again:"M4 11a8 8 0 1 1 1 6M4 5v6h6",check:"M4 12l5 5L20 6",
  calendar:"M4 5h16v16H4zM8 3v4m8-4v4M4 10h16M9 15h1m4 0h1",
  chat:"M4 17a9 8 0 1 1 5 3L3 22zM8 11h.2m3.8 0h.2m3.8 0h.2"
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg>`;
const esc = s => String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const btn = (action, label, cls="", aria="") => `<button type="button" class="${cls}" data-act="${esc(action)}" ${aria?'aria-label="'+esc(aria)+'"':""}>${label}</button>`;
const sound = (text,label="예문 듣기") => btn("hear:"+text,icon("sound"),"round",label);
const talk = text => btn("talk:"+text,icon("mic")+"따라 말하기","soft");
const tabs = {home:"홈",grammar:"문법",words:"표현",shelf:"내 단어장",search:"사전"};
let queuedTab;
let state, lessons, words, tab="home", screen="home", index, step, queue, cursor, flipped, answer, saving=false;
let query="", result, request=0, deckType, savedTab="saved";
const next = () => lessons.findIndex((_,i)=>!state.passed.includes(i));
const number = i => i ? "Lesson "+String(i).padStart(2,"0") : "입문";
const group = i => i===0 ? "기초" : (i<=5?1:i<=10?2:i<=14?3:4)+"단계";
const title = (text,back) => `<h1>${back?btn(back,icon("back"),"bare","뒤로"):""}${text}</h1>`;
const progress = (n,total) => `<progress value="${n}" max="${total}" aria-label="진도"></progress>`;
const row = (action, symbol, name, detail, style, label) =>
  btn(action,`<span class="tile ${style}">${symbol}</span><strong>${name}</strong><small>${detail}</small>${icon("arrow")}`,"row",label);
function rows(){
  const count = list => list.filter(w=>state.done.includes(w)).length;
  return row("deck:word","Aa","단어",count(state.today.slice(0,10))+" / 10","blue","단어 10개")+
    row("deck:phrase",icon("chat"),"숙어",count(state.today.slice(10))+" / 3","violet","숙어 3개")+
    row("deck:review",icon("again"),"다시 볼 표현",state.review.length+"개","mint","다시 볼 표현");
}
function home(){
  const i=next(), l=lessons[Math.max(0,i)];
  const date = new Date(state.day+"T00:00:00");
  const dateText=date.toLocaleDateString("ko-KR",{month:"long",day:"numeric",weekday:"long"});
  const w = state.today[10], ex=words[w][0];
  return `<div class="between heading"><h1>오늘의 학습</h1><small>${icon("calendar")}${dateText}</small></div>
  <div class="dashboard">
   <section class="hero">
    <img src="/books.svg" alt="">
    <div class="tag">${icon("grammar")} 문법 학습</div>
    <div class="meta">${i<0?"전 과정 완료":i===0?"INTRO":group(i)+" · "+number(i)}</div>
    <h2>${i<0?"모두 마쳤어요!":l.title}</h2>
    <div class="track"><div class="between"><span>전체 진도</span><span>${state.passed.length} / 21</span></div>${progress(state.passed.length,21)}</div>
    ${btn(i<0?"grammar":"lesson:"+i,(i<0?"복습하기":i===0&&!state.passed.length&&!state.solved.length?"학습 시작하기":"학습 이어하기")+icon("next"),"primary")}
   </section>
   <section class="daily"><div class="between"><h2>오늘의 표현</h2><b class="pill">${state.done.length} / 13</b></div>${rows()}</section>
   <section class="sentence"><div class="between"><h2>오늘의 한 문장</h2>${btn("search:"+w,w+icon("arrow"),"link")}</div>
    <div class="example"><div><h3 lang="en">${ex.en}</h3><p>${ex.ko}</p></div>
     <div class="actions">${btn("hear:"+ex.en,icon("sound")+"듣기","soft")}${talk(ex.en)}</div></div>
   </section>
  </div>`;
}
function grammar(){
  const groups = ["입문","1단계 · 품사","2단계 · 동사","3단계 · 준동사","4단계 · 문장의 연결"];
  return title("문법 학습")+[0,1,6,11,15].map((n,g)=>`<section><h2>${groups[g]}</h2>
    ${lessons.slice(n,[1,6,11,15,21][g]).map((l,k)=>{
      const i=n+k, passed=state.passed.includes(i);
      return btn("lesson:"+i,`<span class="num">${i||"시작"}</span><strong>${l.title}</strong>
      <small>${passed?"완료":i===next()?"이어서":""}</small>${icon(passed?"check":"arrow")}`,"row "+(passed||i===next()?"accent":""));
    }).join("")}</section>`).join("");
}
function lesson(){
  const unit=lessons[index], l=unit.steps[step], ok=answer===l.answer;
  const more=step+1<unit.steps.length;
  return title(number(index)+([5,10,14,20].includes(index)?" · Part 6":""),"grammar")+
    `<section><div class="between"><h2>${unit.title}</h2><b class="pill">${step+1} / ${unit.steps.length}</b></div><p>${l.rule}</p><div class="inset">
      <div class="between"><h3 lang="en">${l.en}</h3>${sound(l.en)}</div><p>${l.ko}</p>${talk(l.en)}</div></section>
    <section><b class="blueText">연습 문제</b><h3>${l.question}</h3>
    ${l.choices.map(c=>btn("answer:"+c,c,"choice "+(answer===c?ok?"correct":"wrong":""))).join("")}
    ${answer?`<div role="status"><h3>${ok?"정답이에요!":"다시 생각해 보세요"}</h3><p>${l.why}</p></div>`:""}
    ${ok&&more?btn("step","다음 문제","primary"):ok?btn(index===20?"grammar":"lesson:"+(index+1),index===20?"전체 문법 보기":"다음 수업","primary"):""}</section>`;
}
function cards(){
  const w=queue[cursor], ex=words[w][0];
  return title(({word:"오늘의 단어",phrase:"오늘의 숙어",review:"다시 볼 표현"})[deckType],"words")+
    `<section class="flash"><small>${cursor+1} / ${queue.length}</small>${progress(cursor+1,queue.length)}
    <h2 lang="en">${w}</h2><div class="actions">${sound(w,"표현 듣기")}${talk(w)}</div>
    ${flipped?`<h3>${ex.meaning}</h3><div class="inset"><div class="between"><h3 lang="en">${ex.en}</h3>${sound(ex.en)}</div>
      <p>${ex.ko}</p>${talk(ex.en)}</div>
      ${btn("search:"+w,"사전에서 더 보기"+icon("arrow"),"link")}
      <div class="actions">${btn("again","다시 볼래요","secondary")}${btn("know","외웠어요","primary")}</div>`:
    btn("flip","뜻 확인하기","primary")}</section>`;
}
function source(w){
  return `<small class="source"><a href="https://ko.wiktionary.org/wiki/${encodeURIComponent(w)}#영어" target="_blank" rel="noreferrer">위키낱말사전 기여자</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">CC BY-SA 4.0</a> · 발췌·정리</small>`;
}
function meaning(w,item,i,inShelf=false){
  const saved=state.saved.some(s=>s.word===w&&s.meaning===item.meaning);
  return `<article><div class="between"><strong>${esc(item.meaning)}</strong>
    ${btn((inShelf?"delete:":saved?"remove:":"save:")+i,icon("shelf"),"round "+(saved?"filled":""),item.meaning+(saved?" 저장 취소":" 저장"))}</div>
    ${item.en?`<div class="between"><p lang="en">${esc(item.en)}</p>${sound(item.en)}</div><small>${esc(item.ko||"제공된 해석이 없어요.")}</small>`:
      item.wiki?"<small>제공된 예문이 없어요.</small>":""}
    ${item.wiki?source(item.source||w):""}</article>`;
}
function shelf(){
  return title("내 단어장")+`<div class="segments">${btn("list:saved","저장한 뜻 "+state.saved.length,savedTab==="saved"?"selected":"")}${btn("list:review","다시 볼 표현 "+state.review.length,savedTab==="review"?"selected":"")}</div>`+
    (savedTab==="saved"?state.saved.map((s,i)=>`<section><div class="between"><h2 lang="en">${esc(s.word)}</h2>${sound(s.word,"표현 듣기")}</div>${meaning(s.word,s,i,true)}</section>`).join("")||
    '<section><h2>아직 저장한 뜻이 없어요</h2><p>사전에서 원하는 뜻 옆의 책갈피를 눌러 보세요.</p>'+btn("search","사전 열기","primary")+'</section>':
    `<section>${state.review.length?btn("deck:review","복습 시작하기","primary")+state.review.map(w=>btn("search:"+w,w+icon("arrow"),"row")).join(""):"다시 볼 표현이 없어요."}</section>`);
}
function search(){
  const input=`<form id="search"><input type="search" aria-label="영어 단어 또는 숙어" placeholder="영어 단어나 숙어를 입력해 주세요" maxlength="80" value="${esc(query)}"><button aria-label="검색">${icon("search")}</button></form>`;
  let body="";
  if(!query) body=`<section><h2>이런 표현은 어때요?</h2><div class="chips">${["run","get","take","look up","book"].map(w=>btn("search:"+w,w,"soft")).join("")}</div></section>`;
  else if(!result) body="<p>사전에서 찾고 있어요.</p>";
  else body=`<section><div class="between"><h2 lang="en">${esc(query)}</h2>${sound(query,"표현 듣기")}</div>
    ${result.failed?"<p>외부 사전에 연결하지 못했어요. 다시 검색해 주세요.</p>":!result.items.length?"<p>검색 결과가 없어요.</p>":""}
    ${result.items.map((s,i)=>meaning(query,s,i)).join("")}</section>
    <section><h2>직접 뜻 추가하기</h2><form id="manual"><input required maxlength="200" aria-label="나만의 뜻" placeholder="저장할 뜻을 적어 주세요"><button>저장</button></form>
    <a class="link" href="https://en.dict.naver.com/#/search?query=${encodeURIComponent(query)}" target="_blank" rel="noreferrer">네이버 영어사전에서 보기 ↗</a></section>`;
  return title("영어사전")+input+'<small class="hint">검색하면 영어 검색어를 한국어 위키낱말사전에 보내요.</small>'+body;
}
function render(top=true) {
  closeMedia();
  nav.innerHTML=Object.entries(tabs).map(([id,name])=>btn(id,icon(id)+name,tab===id?"active":"")).join("");
  main.innerHTML=({home,grammar,lesson,cards,shelf,search,
    words:()=>title("표현 학습")+`<section><h2>오늘의 표현</h2><p>뜻을 떠올리고 소리 내어 읽어 보세요.</p>${rows()}</section>`,
    finish:()=>title("표현 학습")+`<section><h2>이번 학습을 마쳤어요</h2><p>오늘 외운 표현 ${state.done.length}개 · 다시 볼 표현 ${state.review.length}개</p>${btn("words","표현 목록으로","primary")}</section>`
  })[screen]();
  if(top) window.scrollTo(0,0);
}

async function post(path,data){
  const res=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data),signal:AbortSignal.timeout(12000)});
  if(res.status===409){ location.reload(); throw Error(); }
  if(!res.ok) throw Error();
  return res.json();
}
async function change(data){
  saving=true;
  try{
    state=await post("change",{...data,day:state.day});
    return true;
  }catch{
    notify("저장하지 못했어요. 다시 시도해 주세요.");
    return false;
  }finally{
    saving=false;
    if(queuedTab){
      const pending=queuedTab;
      queuedTab=null;
      setTimeout(()=>nav.querySelector('[data-act="'+pending+'"]')?.click(),0);
    }
  }
}

async function lookup(value){
  const word=value.toLowerCase().trim().replace(/\s+/g," ");
  if(!word || !/^[a-z][a-z '-]*$/.test(word)) return notify("영어 단어나 숙어를 입력해 주세요.");
  const id=++request;
  screen=tab="search";
  query=word;
  result=null;
  render();
  let data;
  try { data=await post("search",{word}); }
  catch { data={failed:true,items:(words[word]||[])}; }
  if(request===id && screen==="search"){
    result=data;
    render(false);
  }
}
document.addEventListener("submit",async e=>{
  e.preventDefault();
  if(saving) return;
  const input=e.target.querySelector("input");
  if(e.target.id==="search") return lookup(input.value);
  if(!input.value.trim()) return notify("뜻을 입력해 주세요.");
  if(await change({type:"save",word:query,meaning:input.value.trim()})){
    input.value="";
    notify("내 단어장에 저장했어요");
  }
});
main.addEventListener("input",e=>{
  if(e.target.type==="search"){
    request++;
    query="";
    result=null;
    while(main.lastElementChild?.className!=="hint" && main.lastElementChild) main.lastElementChild.remove();
  }
});
document.addEventListener("click",async e=>{
  const b=e.target.closest("[data-act]");
  if(!b) return;
  if(saving){
    if(nav.contains(b)){
      queuedTab=b.dataset.act;
      notify("저장 후 이동할게요.");
    }
    return;
  }
  const [action,...rest]=b.dataset.act.split(":"), arg=rest.join(":");
  if(action==="hear") return speak(arg,b);
  if(action==="talk") return practice(arg);
  if(action==="search" && arg) return lookup(arg);
  if(action in tabs){
    tab=screen=action;
    if(tab==="search"){query="";result=null;request++;}
    if(tab==="shelf") savedTab="saved";
  }else if(action==="lesson"){
    index=Number(arg);answer=null;screen="lesson";tab="grammar";
    const pending=lessons[index].steps.findIndex((_,n)=>!state.solved.some(([i,s])=>i===index && s===n));
    step=pending<0?0:pending;
  }else if(action==="step"){
    answer=null;
    step++;
  }else if(action==="answer"){
    const current=lessons[index].steps[step];
    if(answer===current.answer) return;
    if(arg===current.answer && !await change({type:"answer",index,step,answer:arg})) return;
    answer=arg;
    render(false);
    main.querySelector('[role="status"]').scrollIntoView({block:"nearest"});
    return;
  }else if(action==="deck"){
    const list=arg==="review"?state.review:arg==="word"?state.today.slice(0,10):state.today.slice(10);
    if(!list.length) return notify("아직 다시 볼 표현이 없어요.");
    const remaining=list.filter(w=>!state.done.includes(w));
    queue=remaining.length?remaining:list;
    deckType=arg; cursor=0; flipped=false;screen="cards";tab="words";
  }else if(action==="flip"){
    flipped=true;
  }else if(action==="again"||action==="know"){
    if(!await change({type:action,word:queue[cursor]})) return;
    flipped=false;
    if(++cursor===queue.length) screen="finish";
  }else if(action==="list"){
    savedTab=arg;
  }else if(["save","remove","delete"].includes(action)){
    const item=action==="delete"?state.saved[arg]:{...result.items[arg],word:query};
    if(await change({...item,type:action==="save"?"save":"remove"})){
      notify(action==="save"?"내 단어장에 저장했어요":"저장을 취소했어요");
      render(false);
    }
    return;
  }
  render();
});

async function load(){
  try{
    const res=await fetch("/api/data");
    if(!res.ok) throw Error();
    const payload=await res.json();
    ({state,words,lessons}=payload);
    setClips(payload.clips||{});
    if(Object.keys(payload.clips||{}).length){
      document.title="Enlearn · elevenlabs.io";
      const credit=document.createElement("footer");
      credit.textContent="학습 음성 제공 · elevenlabs.io";
      document.body.append(credit);
    }
    render();
  }catch{
    main.innerHTML='<section>학습 기록을 불러오지 못했어요.<p><a href="/">다시 시도하기</a></p></section>';
  }
}
load();
setInterval(()=>{
  if(state && !saving && !document.hidden && new Date(Date.now()+9*3600000).toISOString().slice(0,10)!==state.day){
    fetch("/api/data").then(r=>r.json()).then(data=>{
      if(data.state.day!==state.day) location.reload();
    }).catch(()=>{});
  }
},30000);
