"""Science Bowl Trainer Pro — single-file Streamlit app.

Install: py -m pip install --upgrade "streamlit>=1.50" pandas requests beautifulsoup4 pymupdf
Run: py -m streamlit run app.py

Inputs: output/questions.csv (optional), output/doe_hs_questions.csv (created by importer)
Detailed attempt logs: practice_history.json; aggregate progress: practice_progress.json
"""
import csv
import hashlib
import io
import json
import random
import re
import subprocess
import sys
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, unquote, urljoin, urlsplit

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

BASE = Path(__file__).resolve().parent

FRONTEND_HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color-scheme:light;
 --card:#ffffff;--soft:#f6f7fb;--ink:#111a2e;--muted:#5d6880;--line:#e3e7f0;--accent:#4f46e5;--accent-soft:#eef0ff;
 --ok:#047857;--ok-soft:#e7f8f0;--bad:#b91c1c;--bad-soft:#fdecec;--buzz:#e11d48}
:root[data-theme="dark"]{color-scheme:dark;--card:#161b29;--soft:#1e2536;--ink:#eef1f8;--muted:#9aa5bd;--line:#2d364c;
 --accent:#818cf8;--accent-soft:#272b52;--ok:#34d399;--ok-soft:#0f3a2e;--bad:#f87171;--bad-soft:#431c22}
*{box-sizing:border-box}body{margin:0;padding:6px;background:transparent;color:var(--ink)}
.player{position:relative;overflow:hidden;border:1px solid var(--line);border-radius:20px;background:var(--card);padding:22px;box-shadow:0 2px 6px rgba(15,23,42,.08)}
.player::before{content:"";position:absolute;inset:0 0 auto 0;height:5px;background:var(--subject,var(--accent))}
.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.between{justify-content:space-between}
.pill{padding:6px 13px;border-radius:30px;font-size:12px;font-weight:800;letter-spacing:.08em;background:var(--soft);color:var(--muted)}
.player[data-phase="reading"] .pill,.player[data-phase="intro"] .pill{background:var(--accent-soft);color:var(--accent)}
.player[data-phase="answer"] .pill{background:var(--buzz);color:#fff}
.tag{font-size:12px;font-weight:700;border:1px solid var(--line);padding:5px 10px;border-radius:30px}
.tag.subject{border-color:var(--subject,var(--accent));box-shadow:inset 4px 0 0 var(--subject,var(--accent));padding-left:13px}
.settings{justify-content:flex-end;margin:12px 0 14px;gap:8px}
.toggle{display:flex;align-items:center;gap:6px;font-size:13px;cursor:pointer;padding:6px 11px;border:1px solid var(--line);border-radius:30px;background:var(--soft)}
.toggle input{accent-color:var(--accent);margin:0}
select,input[type=text]{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:11px;padding:12px}
select{padding:6px;max-width:220px;font-size:12px}
.display{min-height:170px;border:1px solid var(--line);border-radius:15px;background:var(--soft);padding:24px;font-size:22px;line-height:1.65;font-weight:600;white-space:pre-wrap;overflow-wrap:anywhere}
.display em{font-weight:400;color:var(--muted);font-size:17px}
.intro{text-align:center;padding-top:18px;white-space:normal}.intro strong{display:block;font-size:30px;letter-spacing:.05em}
.intro span{font-size:15px;color:var(--muted);letter-spacing:.14em}
.bar{height:8px;margin:12px 0 7px;background:var(--line);border-radius:20px;overflow:hidden}.fill{height:100%;background:var(--accent);width:0;transition:width .12s linear}
.details{font-size:12px;color:var(--muted);margin-bottom:6px}
button,.linkbtn{border-radius:12px;border:1px solid var(--line);background:var(--card);color:var(--ink);padding:12px 17px;font:inherit;font-weight:700;cursor:pointer;text-decoration:none;transition:transform .08s,filter .15s}
button:hover:not(:disabled),.linkbtn:hover{filter:brightness(.95);border-color:var(--accent)}button:active:not(:disabled){transform:scale(.98)}
button:disabled{opacity:.4;cursor:not-allowed}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.primary{background:#4f46e5;color:#fff;border-color:#4f46e5}
.buzz{display:block;width:100%;background:var(--buzz);color:#fff;border-color:var(--buzz);font-size:22px;letter-spacing:.06em;padding:19px;margin:12px 0 10px}
.buzz:hover:not(:disabled){border-color:var(--buzz)}
.buzz:not(:disabled){animation:pulse 1.5s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(225,29,72,.5)}70%{box-shadow:0 0 0 11px rgba(225,29,72,0)}100%{box-shadow:0 0 0 0 rgba(225,29,72,0)}}
.controls button{flex:1}
.panel{padding:18px;border:1px solid var(--line);border-radius:15px;margin-top:16px;animation:rise .2s ease-out}
@keyframes rise{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.timer{font-size:38px;font-weight:800;font-variant-numeric:tabular-nums;color:var(--accent)}.timer.danger{color:var(--buzz)}
.countfill{transition:none}.countfill.danger{background:var(--buzz)}
.muted{font-size:13px;color:var(--muted)}
input[type=text]{width:100%;margin:8px 0 12px}
.choice-list{display:grid;gap:9px;margin:12px 0}
.choice{position:relative;display:flex;align-items:center;gap:11px;border:2px solid var(--line);padding:12px;border-radius:12px;cursor:pointer;overflow-wrap:anywhere}
.choice:hover{border-color:var(--accent)}.choice:has(input:checked){border-color:var(--accent);background:var(--accent-soft)}
.choice input{position:absolute;opacity:0}.choice:has(input:focus-visible){outline:3px solid var(--accent)}
.letter{display:grid;place-items:center;flex:0 0 30px;height:30px;border-radius:8px;background:var(--soft);border:1px solid var(--line);font-weight:800}
.choice:has(input:checked) .letter{background:#4f46e5;color:#fff}
.result{background:var(--accent-soft);border-left:4px solid var(--accent);border-radius:8px;padding:14px;margin:9px 0;font-weight:700;overflow-wrap:anywhere}
.verdict{margin:8px 0 12px;font-size:14px;font-weight:700}
.grade{flex:1}.right{color:var(--ok)}.wrong{color:var(--bad)}
.grade.suggested{box-shadow:0 0 0 3px var(--accent)}
.message{padding:13px;border-radius:11px;margin-top:14px;background:var(--accent-soft);font-weight:700;animation:rise .2s}
.message.ok{background:var(--ok-soft);color:var(--ok)}.message.bad{background:var(--bad-soft);color:var(--bad)}
.next{display:block;width:100%;background:#047857;color:#fff;border-color:#047857;margin-top:12px;font-size:17px}
.tools{margin-top:12px}.tools .linkbtn,.tools button{font-size:13px;padding:9px 13px}
.hint{margin:14px 0 0;font-size:12px;color:var(--muted);text-align:center}
kbd{border:1px solid var(--line);border-bottom-width:3px;border-radius:5px;padding:0 5px;background:var(--soft);font-family:inherit;font-weight:700}
.confetti{position:absolute;top:-12px;width:8px;height:12px;pointer-events:none;animation:fall 1.3s ease-in forwards}
@keyframes fall{to{transform:translateY(520px) rotate(600deg);opacity:0}}
[hidden]{display:none!important}
@media(max-width:580px){.player{padding:14px}.display{font-size:19px;min-height:135px;padding:17px}.settings{justify-content:flex-start}.hint{display:none}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.confetti{display:none}}
</style></head><body>
<div class="player" id="player" data-phase="ready">
 <div class="row between">
  <span id="state" class="pill" aria-live="polite">READY</span>
  <span class="row"><span id="tagSubject" class="tag subject"></span><span id="tagKind" class="tag"></span><span id="tagFormat" class="tag"></span></span>
 </div>
 <div class="row settings">
  <label class="toggle"><input id="voice" type="checkbox"> 🔊 Voice</label>
  <select id="voiceList" aria-label="Narrator voice" hidden></select>
  <label class="toggle"><input id="sounds" type="checkbox" checked> 🎵 Sounds</label>
  <label class="toggle"><input id="showText" type="checkbox" checked> Show text</label>
  <label class="toggle"><input id="showBar" type="checkbox" checked> Progress bar</label>
 </div>
 <div class="display" id="display"></div>
 <div id="progressArea"><div class="bar"><div class="fill" id="fill"></div></div><div class="row between details"><span id="words"></span><span id="readTime"></span></div></div>
 <div id="readerButtons">
  <button id="buzz" class="buzz" disabled>🔔 BUZZ</button>
  <div class="row controls">
   <button id="start" class="primary">▶ Start Reading</button>
   <button id="restart">↺ Restart</button>
   <button id="skip">⏭ Skip</button>
  </div>
 </div>
 <div id="answerPanel" class="panel" hidden>
  <div class="row between"><div><b id="answerLabel">Answer window</b><div class="muted" id="answerSubtitle"></div></div><div id="timer" class="timer">5.0s</div></div>
  <div class="bar"><div class="fill countfill" id="countFill"></div></div>
  <div id="choices" class="choice-list" hidden></div>
  <input type="text" id="typed" autocomplete="off" spellcheck="false" placeholder="Type your answer and press Enter" aria-label="Your answer">
  <button class="primary" id="lock">Lock in answer ↵</button>
 </div>
 <div class="panel" id="reviewPanel" hidden>
  <strong>Official answer</strong><div class="result" id="official"></div>
  <div class="muted" id="yourResponse"></div>
  <div class="verdict" id="verdict"></div>
  <div id="gradeButtons" class="row"><button id="right" class="grade right">✅ I was correct</button><button id="wrong" class="grade wrong">❌ I was incorrect</button></div>
 </div>
 <div class="message" id="message" role="status" hidden></div>
 <button class="next" id="next" hidden>Next question →</button>
 <div class="row tools" id="researchTools" hidden><button id="copyQuestion" type="button">📋 Copy complete question</button><a class="linkbtn" id="googleQuestion" href="https://www.google.com/" target="_blank" rel="noopener noreferrer">🔍 Search question on Google ↗</a><span class="muted" id="copiedNote" aria-live="polite"></span></div>
 <p class="hint" id="hint"></p>
</div>
<script>
(() => {
 'use strict';
 const $=id=>document.getElementById(id);
 const send=(type,data={})=>window.parent.postMessage({isStreamlitMessage:true,type,...data},'*');
 const notify=value=>send('streamlit:setComponentValue',{value,dataType:'json'});
 // Measure the card itself. Measuring the document made the frame grow on every update.
 let lastHeight=0;
 const resize=()=>{const h=Math.ceil($('player').offsetHeight+16);if(h!==lastHeight){lastHeight=h;send('streamlit:setFrameHeight',{height:h});}};
 const synth=window.speechSynthesis;
 const pref=(name,fallback)=>{try{let v=localStorage.getItem('sb_'+name);return v===null?fallback:v==='true';}catch(_){return fallback;}};
 const store=(name,val)=>{try{localStorage.setItem('sb_'+name,String(val));}catch(_){}};
 for(const [id,fallback] of [['voice',false],['sounds',true],['showText',true],['showBar',true]])$(id).checked=pref(id,fallback);
 if(!synth){$('voice').checked=false;$('voice').disabled=true;$('voice').title='Speech synthesis is unavailable in this browser';}
 let preferredVoice='';try{preferredVoice=localStorage.getItem('sb_voiceName')||'';}catch(_){}
 const COLORS={'biology':'#16a34a','chemistry':'#9333ea','physics':'#2563eb','mathematics':'#ea580c','earth and space':'#0891b2','energy':'#ca8a04','general science':'#db2777'};
 let args=null,instance=null,wordList=[],wordStarts=[],spokenQuestion='',phase='ready';
 let introToken=0,shown=0,playing=false,tickAt=0,accumMs=0;
 let voiceActive=false,utterance=null,voiceToken=0,voiceStart=0,voiceBase=0,voiceMaxMs=0,boundaries=false;
 let answerStart=0,deadline=0,answerOrigin='',buzzPct=0,answerTime=0,submitted='',sent=false,saved=false;
 let lastShown=-1,lastSecond=0,audio=null;
 const now=()=>performance.now();
 const cap=(value,min,max)=>Math.max(min,Math.min(max,value));
 const options=()=>Array.isArray(args?.options)?args.options:[];
 const limit=()=>args?.kind==='BONUS'?20:5;
 const rate=()=>cap(Number(args?.words_per_second||3),0.5,15);
 const percentRead=()=>wordList.length?Math.round(shown/wordList.length*1000)/10:0;
 const newId=()=>window.crypto?.randomUUID?.()||`${Date.now()}-${Math.random()}`;

 function beep(freq,duration,delay=0,type='sine'){
  if(!$('sounds').checked)return;
  try{audio=audio||new (window.AudioContext||window.webkitAudioContext)();audio.resume();
   const o=audio.createOscillator(),g=audio.createGain(),at=audio.currentTime+delay;o.type=type;o.frequency.value=freq;
   g.gain.setValueAtTime(.12,at);g.gain.exponentialRampToValueAtTime(.001,at+duration);
   o.connect(g).connect(audio.destination);o.start(at);o.stop(at+duration);}catch(_){}
 }
 function confetti(){
  const colors=Object.values(COLORS);
  for(let i=0;i<34;i++){const c=document.createElement('i');c.className='confetti';c.style.left=Math.random()*100+'%';
   c.style.background=colors[i%colors.length];c.style.animationDelay=Math.random()*.3+'s';$('player').appendChild(c);setTimeout(()=>c.remove(),1800);}
 }
 function populateVoices(){if(!synth)return;let list=$('voiceList');let vs=synth.getVoices();list.replaceChildren();list.appendChild(new Option('Default voice',''));
  for(const v of vs)list.appendChild(new Option(`${v.name} (${v.lang})`,v.name));
  list.value=vs.some(v=>v.name===preferredVoice)?preferredVoice:'';list.hidden=!$('voice').checked||!vs.length;resize();}
 if(synth){synth.addEventListener?.('voiceschanged',populateVoices);populateVoices();}

 function haltVoice(){voiceToken++;voiceActive=false;utterance=null;try{synth?.cancel();}catch(_){}}
 function stopActivity(){introToken++;haltVoice();playing=false;}
 function say(text,{onBoundary,onEnd,onFail}){
  if(!synth||!$('voice').checked)return false;
  try{haltVoice();const token=++voiceToken;const u=new SpeechSynthesisUtterance(text);utterance=u;
   u.lang='en-US';u.rate=cap(rate()/3,0.6,2.1);const chosen=synth.getVoices().find(v=>v.name===$('voiceList').value);if(chosen)u.voice=chosen;
   u.onboundary=e=>{if(token===voiceToken)onBoundary?.(e.charIndex||0);};
   u.onend=()=>{if(token!==voiceToken)return;voiceActive=false;onEnd?.();};
   u.onerror=()=>{if(token!==voiceToken)return;voiceActive=false;onFail?.();};
   voiceActive=true;voiceStart=now();synth.speak(u);return true;}catch(_){voiceActive=false;return false;}
 }
 function continueSilently(){
  haltVoice();accumMs=shown*1000/rate();tickAt=now();
  $('message').hidden=false;$('message').className='message';$('message').textContent='Voice playback stopped, so the question is continuing silently.';
  resize();
 }
 // Reads from the current word, so pause and resume behave the same in every browser.
 function speakFromHere(){
  const offset=wordStarts[shown]||0;voiceBase=shown;boundaries=false;
  const words=wordList.length-shown,speed=cap(rate()/3,0.6,2.1);voiceMaxMs=words/(1.5*speed)*1000+10000;
  return say(spokenQuestion.slice(offset),{
   onBoundary:ch=>{if(phase!=='reading')return;boundaries=true;const at=offset+ch;let i=0;while(i<wordStarts.length&&wordStarts[i]<=at)i++;shown=Math.max(shown,i);render();},
   onEnd:()=>{if(phase!=='reading')return;shown=wordList.length;beginAnswer('finished');},
   onFail:()=>{if(phase==='reading')continueSilently();}
  });
 }

 function reset(){
  stopActivity();phase='ready';shown=0;tickAt=0;accumMs=0;sent=false;saved=false;answerStart=0;deadline=0;answerTime=0;answerOrigin='';buzzPct=0;submitted='';lastShown=-1;
  $('typed').value='';$('message').hidden=true;$('next').disabled=false;
  for(const r of $('choices').querySelectorAll('input'))r.checked=false;render();
 }
 function makeChoices(){
  const box=$('choices');box.replaceChildren();const opts=options();box.hidden=!opts.length;$('typed').hidden=!!opts.length;
  for(const o of opts){const label=document.createElement('label');label.className='choice';
   const radio=document.createElement('input');radio.type='radio';radio.name='option';radio.value=o.letter;
   const letter=document.createElement('span');letter.className='letter';letter.textContent=o.letter;
   const text=document.createElement('span');text.textContent=o.text;label.append(radio,letter,text);box.appendChild(label);}
 }
 function configure(data){
  if(!data?.instance_id)return;const isNew=instance!==data.instance_id;args=data;
  if(isNew){instance=data.instance_id;spokenQuestion=String(data.question||'').trim();const opts=options();
   // Avoid duplicating choices already printed inside the question.
   if(opts.length&&!opts.every(o=>spokenQuestion.toLowerCase().includes(String(o.text||'').toLowerCase())))spokenQuestion+='\n\n'+opts.map(o=>`${o.letter}) ${o.text}`).join('\n');
   wordList=[];wordStarts=[];for(const m of spokenQuestion.matchAll(/\S+/g)){wordList.push(m[0]);wordStarts.push(m.index);}
   $('player').style.setProperty('--subject',COLORS[String(data.subject).toLowerCase()]||'#4f46e5');
   makeChoices();reset();if(document.hasFocus())$('start').focus({preventScroll:true});}
  if(data.saved&&!saved){stopActivity();saved=true;sent=true;phase='graded';shown=wordList.length;submitted=String(data.saved.your_answer||'');
   const status=String(data.saved.status||'incorrect');$('message').hidden=false;$('message').className=data.saved.correct?'message ok':'message bad';
   $('message').textContent=data.saved.correct?'🎉 Correct! Saved to history.':({timeout:'⏱ Time ran out. Recorded as a miss.',skipped:'⏭ Skipped. Recorded as a miss.'}[status]||'Not this time. Saved for review.');}
  render();
 }
 function beginIntro(){
  const token=++introToken;render();
  const go=()=>{if(token===introToken&&phase==='intro'&&playing)startQuestion();};
  const spoke=say(`${args.subject}. ${args.kind}. ${args.format}.`,{onEnd:go,onFail:go});
  setTimeout(go,spoke?6000:1100);
 }
 function startQuestion(){phase='reading';tickAt=now();accumMs=0;speakFromHere();render();}
 function start(){
  if(phase==='ready'||phase==='paused_intro'){phase='intro';playing=true;beginIntro();}
  else if(phase==='paused'){phase='reading';playing=true;tickAt=now();if(shown<wordList.length)speakFromHere();else beginAnswer('finished');}
  render();
 }
 function pause(){
  if(phase==='intro'){stopActivity();phase='paused_intro';render();return;}
  if(phase!=='reading')return;
  if(!voiceActive){updateSilent(now());if(phase!=='reading')return;accumMs+=now()-tickAt;}
  haltVoice();playing=false;phase='paused';render();
 }
 function updateSilent(t){
  if(phase!=='reading'||!playing||voiceActive)return;const elapsed=accumMs+(t-tickAt);
  shown=Math.max(shown,cap(Math.floor(elapsed*rate()/1000),0,wordList.length));if(shown>=wordList.length)beginAnswer('finished');
 }
 function buzz(){
  if(!['reading','paused'].includes(phase))return;
  if(phase==='reading'&&!voiceActive)updateSilent(now());if(phase!=='reading'&&phase!=='paused')return;
  buzzPct=percentRead();beep(220,.28,0,'square');beginAnswer('buzzed');
 }
 function beginAnswer(origin){
  if(!['reading','paused'].includes(phase))return;stopActivity();phase='answer';answerOrigin=origin;
  if(origin==='finished'){shown=wordList.length;buzzPct=100;}
  answerStart=now();deadline=answerStart+limit()*1000;lastSecond=limit();render();
  setTimeout(()=>{if(phase!=='answer')return;if($('typed').hidden)$('choices').querySelector('input')?.focus({preventScroll:true});else $('typed').focus({preventScroll:true});},60);
 }
 function selectedAnswer(){
  if(!$('typed').hidden)return $('typed').value.trim();const c=$('choices').querySelector('input:checked');if(!c)return'';
  const opt=options().find(o=>o.letter===c.value);return`${c.value}) ${opt?.text||''}`;
 }
 // Returns true or false when the response can be compared reliably, otherwise null.
 function suggestion(){
  if(!submitted)return null;const official=String(args.answer||'');
  const norm=s=>String(s).toLowerCase().replace(/[^\p{L}\p{N}.\-−\/^+]+/gu,' ').trim().replace(/\.+$/,'');
  if(options().length){const m=official.match(/^\s*([WXYZ])(?:\s*[).:]|\s*$|\s+[-–—]\s)/i);
   if(m)return submitted[0].toUpperCase()===m[1].toUpperCase();
   const o=options().find(o=>o.letter===submitted[0]);return o&&norm(o.text)===norm(official)?true:null;}
  return norm(submitted)===norm(official)||norm(submitted)===norm(official.replace(/\s+\([^)]*\)/g,''))?true:null;
 }
 function lock(){if(phase!=='answer')return;if(now()>=deadline){timeout();return;}submitted=selectedAnswer();answerTime=(now()-answerStart)/1000;phase='review';
  // Release the hidden answer box so the C and I keys work right away.
  document.activeElement?.blur();render();}
 function timeout(){if(phase!=='answer')return;submitted=selectedAnswer();answerTime=limit();finish(false,'timeout');}
 function skip(){if(!['ready','intro','paused_intro','reading','paused'].includes(phase))return;stopActivity();submitted='';answerTime=0;buzzPct=percentRead();finish(false,'skipped');}
 function finish(correct,status){
  if(sent||!args||phase==='graded')return;stopActivity();sent=true;phase='graded';render();
  if(correct){beep(660,.15);beep(880,.25,.13);confetti();}else if(status!=='skipped'){beep(200,.3,0,'triangle');}
  notify({event:'graded',event_id:newId(),question_id:args.question_id,instance_id:args.instance_id,
   status,correct:correct===true,your_answer:submitted,response_seconds:answerTime,buzz_percent:buzzPct,answered_after_read:answerOrigin==='finished'});
 }
 function goNext(){if(!saved||!args||$('next').disabled)return;$('next').disabled=true;notify({event:'next',event_id:newId(),instance_id:args.instance_id,question_id:args.question_id});}

 function render(){
  if(!args)return;
  $('player').dataset.phase=phase;
  $('state').textContent={ready:'READY',intro:'ANNOUNCING',paused_intro:'PAUSED',reading:'READING',paused:'PAUSED',answer:'ANSWER NOW',review:'CHECK ANSWER',graded:'RECORDED'}[phase];
  $('tagSubject').textContent=args.subject;$('tagKind').textContent=`${args.kind} · ${args.kind==='BONUS'?10:4} pts`;$('tagFormat').textContent=args.format;
  const box=$('display'),done=phase==='review'||phase==='graded',showText=$('showText').checked;box.replaceChildren();
  const note=text=>{const em=document.createElement('em');em.textContent=text;box.appendChild(em);};
  if(phase==='intro'||phase==='paused_intro'){const x=document.createElement('div');x.className='intro';
   const a=document.createElement('strong'),b=document.createElement('span');a.textContent=args.subject;b.textContent=`${args.kind} · ${args.format}`;x.append(a,b);box.appendChild(x);}
  else if(done)box.textContent=spokenQuestion;
  else if(phase==='ready')note('Press Start Reading or the space bar to begin.');
  else if(!showText)note('Question text hidden. Listen and buzz.');
  else if(shown>0)box.textContent=wordList.slice(0,shown).join(' ');
  else note('Listen for the question…');
  $('progressArea').hidden=!$('showBar').checked;
  $('fill').style.width=`${wordList.length?100*shown/wordList.length:0}%`;
  $('words').textContent=`${shown} / ${wordList.length} words`;
  $('readTime').textContent=shown>=wordList.length?'Question read':`${Math.round(percentRead())}% revealed`;
  const active=['ready','intro','paused_intro','reading','paused'].includes(phase);
  $('readerButtons').hidden=!active;$('start').textContent=phase==='reading'||phase==='intro'?'⏸ Pause':phase==='ready'?'▶ Start Reading':'▶ Resume';
  $('restart').disabled=phase==='ready';$('buzz').disabled=!['reading','paused'].includes(phase);
  $('voice').disabled=phase!=='ready'||!synth;$('voiceList').disabled=phase!=='ready';
  $('answerPanel').hidden=phase!=='answer';$('answerLabel').textContent=`${args.kind}: ${limit()} second answer window`;
  $('answerSubtitle').textContent=answerOrigin==='buzzed'?`You buzzed at ${buzzPct}% of the question`:'Question finished. Timer started.';
  $('reviewPanel').hidden=!done;$('official').textContent=done?String(args.answer||''):'';
  $('yourResponse').textContent=submitted?`Your response: ${submitted}`:'No answer submitted.';
  const hint=phase==='review'?suggestion():null;
  $('verdict').hidden=hint===null;$('verdict').textContent=hint===true?'✔ Your response appears to match.':hint===false?'✘ That is a different choice from the official answer.':'';
  $('verdict').className='verdict '+(hint?'right':'wrong');
  $('right').classList.toggle('suggested',hint===true);$('wrong').classList.toggle('suggested',hint===false);
  $('gradeButtons').hidden=phase!=='review';
  $('next').hidden=!saved;$('next').textContent=args.is_last?'See my results 🏁':'Next question →';
  // Search tools appear only after the answer is locked, never while the timer runs.
  $('researchTools').hidden=!done;
  $('googleQuestion').href='https://www.google.com/search?q='+encodeURIComponent(spokenQuestion);
  if(phase==='graded'&&!saved){$('message').hidden=false;$('message').className='message';$('message').textContent='Saving your attempt…';}
  $('hint').innerHTML=phase==='answer'?(options().length?'<kbd>W</kbd> <kbd>X</kbd> <kbd>Y</kbd> <kbd>Z</kbd> choose · <kbd>Enter</kbd> lock in':'<kbd>Enter</kbd> lock in your answer'):
   phase==='review'?'<kbd>C</kbd> correct · <kbd>I</kbd> incorrect':phase==='graded'?'<kbd>N</kbd> next question':'<kbd>Space</kbd> start, then buzz (click the card first)';
  if(phase==='answer')tickTimer(now());
  resize();
 }
 function tickTimer(t){
  const remain=Math.max(0,(deadline-t)/1000),danger=remain<=2;$('timer').textContent=remain.toFixed(1)+'s';
  $('timer').classList.toggle('danger',danger);$('countFill').classList.toggle('danger',danger);$('countFill').style.width=`${100*remain/limit()}%`;
  const second=Math.ceil(remain);if(second<lastSecond){lastSecond=second;if(second<=3&&second>0)beep(520,.07);}
 }
 function frame(){
  const t=now();
  if(phase==='reading'&&playing){
   if(voiceActive){
    const elapsed=t-voiceStart;
    // Some browsers stop speaking without saying so; do not leave the question stuck.
    if((elapsed>2500&&!synth.speaking&&!synth.pending)||elapsed>voiceMaxMs)continueSilently();
    else if(!boundaries&&elapsed>550){const estimate=voiceBase+Math.floor(elapsed*rate()/1000);shown=Math.max(shown,Math.min(wordList.length-1,estimate));}
   }else updateSilent(t);
   if(shown!==lastShown){lastShown=shown;render();}
  }
  if(phase==='answer'){tickTimer(now());if(now()>=deadline)timeout();}
  requestAnimationFrame(frame);
 }
 $('start').addEventListener('click',()=>['reading','intro'].includes(phase)?pause():start());
 $('restart').addEventListener('click',reset);$('buzz').addEventListener('click',buzz);$('skip').addEventListener('click',skip);$('lock').addEventListener('click',lock);
 $('right').addEventListener('click',()=>finish(true,'correct'));$('wrong').addEventListener('click',()=>finish(false,'incorrect'));
 $('next').addEventListener('click',goNext);
 $('copyQuestion').addEventListener('click',async()=>{
  try{await navigator.clipboard.writeText(spokenQuestion);$('copiedNote').textContent='Copied!';}
  catch(_){const t=document.createElement('textarea');t.value=spokenQuestion;document.body.appendChild(t);t.select();const ok=document.execCommand('copy');t.remove();$('copiedNote').textContent=ok?'Copied!':'Copy not allowed; use the question bank to select text.';}
  setTimeout(()=>{$('copiedNote').textContent='';},2200);});
 for(const id of ['showText','showBar','sounds'])$(id).addEventListener('change',e=>{store(id,e.target.checked);e.target.blur();render();});
 $('voice').addEventListener('change',e=>{store('voice',e.target.checked);e.target.blur();populateVoices();});
 $('voiceList').addEventListener('change',e=>{preferredVoice=e.target.value;try{localStorage.setItem('sb_voiceName',preferredVoice);}catch(_){}e.target.blur();});
 const isSpace=e=>e.code==='Space'||e.key===' ';
 document.addEventListener('keydown',e=>{
  if(e.ctrlKey||e.metaKey||e.altKey)return;
  const el=document.activeElement,typing=el?.tagName==='SELECT'||el?.type==='text';
  const key=e.key.toLowerCase();
  if(phase==='answer'){
   if(e.key==='Enter'&&el?.tagName!=='BUTTON'){e.preventDefault();if(!e.repeat)lock();return;}
   if(!typing&&options().length){const r=$('choices').querySelector(`input[value="${key.toUpperCase()}"]`);if(r){e.preventDefault();r.checked=true;r.focus({preventScroll:true});}}
   return;
  }
  if(typing)return;
  if(isSpace(e)&&['ready','intro','reading','paused'].includes(phase)){e.preventDefault();if(e.repeat)return;if(phase==='ready')start();else buzz();}
  else if(e.repeat)return;
  else if(phase==='review'&&key==='c')finish(true,'correct');
  else if(phase==='review'&&key==='i')finish(false,'incorrect');
  else if(key==='n'&&saved){e.preventDefault();goNext();}
 },true);
 // Stops a focused button from also being clicked when Space is released (Firefox).
 document.addEventListener('keyup',e=>{if(isSpace(e)&&document.activeElement?.tagName==='BUTTON')e.preventDefault();},true);
 window.addEventListener('message',e=>{
  if(e.data?.type!=='streamlit:render')return;
  if(e.data.theme?.base)document.documentElement.dataset.theme=e.data.theme.base;
  configure(e.data.args||{});
 });
 window.addEventListener('pagehide',stopActivity);
 if('ResizeObserver'in window)new ResizeObserver(resize).observe($('player'));
 send('streamlit:componentReady',{apiVersion:1});requestAnimationFrame(frame);
})();
</script></body></html>'''

# -----------------------------------------------------------------------------
# OFFICIAL DOE HIGH-SCHOOL SAMPLE-QUESTION IMPORTER
# -----------------------------------------------------------------------------
DOE_PAGE = "https://science.osti.gov/wdts/nsb/Regional-Competitions/Resources/HS-Sample-Questions"
DOE_FILE = BASE / "output" / "doe_hs_questions.csv"
DOE_REPORT = BASE / "output" / "doe_import_report.csv"
DOE_CACHE = BASE / "output" / "doe_pdf_cache"
DOE_YEAR = {1: "2009", 2: "2012", 3: "2007", 4: "2011", 5: "2011",
            6: "2012", 7: "2013", 8: "2014", 9: "2015", 10: "2016", 11: "2017"}
BANK_COLUMNS = ["id", "category", "type", "format", "number", "question", "answer",
                "choice_w", "choice_x", "choice_y", "choice_z", "year", "round",
                "set", "source_file", "source_page", "source_url", "source",
                "needs_review", "review_reasons"]


def clean_cell(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def canonical_category(name):
    raw = clean_cell(name).strip("-–—: ")
    key = raw.casefold().replace("&", "and")
    mapping = {"math": "Mathematics", "mathematics": "Mathematics",
               "earth and space": "Earth and Space", "earth space": "Earth and Space",
               "earth and space science": "Earth and Space", "earth science": "Earth and Space",
               "biology": "Biology", "chemistry": "Chemistry", "physics": "Physics",
               "energy": "Energy", "general science": "General Science"}
    return mapping.get(key, raw.title() if raw.isupper() else raw or "Unknown")


def fingerprint(q):
    return hashlib.sha256((re.sub(r"\W+", "", clean_cell(q.get("question")).casefold()) + "|"
              + canonical_category(q.get("category")) + "|" + str(q.get("type", "")).upper()).encode()).hexdigest()


def get_doe_links(html):
    from bs4 import BeautifulSoup
    doc = BeautifulSoup(html, "html.parser")
    found, used = [], set()
    for a in doc.select("a[href]"):
        url = urljoin(DOE_PAGE, a["href"])
        parsed = urlsplit(url)
        if parsed.hostname != "science.osti.gov" or not parsed.path.lower().endswith(".pdf"):
            continue
        match = re.search(r"sample-set-(\d+)", parsed.path, re.I)
        if not match or "hs-sample-questions" not in parsed.path.lower():
            continue
        if url in used:
            continue
        used.add(url)
        label = clean_cell(a.get_text(" ", strip=True))
        round_match = re.search(r"\bRound\s+(\d+)\b", label, re.I)
        found.append({"url": url, "set": int(match.group(1)),
                      "round": round_match.group(1) if round_match else "", "label": label})
    return found


QUESTION_HEADER = re.compile(
    r"^\s*(?P<number>\d{1,2})\s*[).]\s*(?P<category>[A-Za-z& /\-]+?)\s*"
    r"(?:[—–-]\s*)?(?P<format>Multiple\s+Choice|Short\s+Answer)\s*(?P<rest>.*)$", re.I)
KIND_HEADER = re.compile(r"^\s*(TOSS[\s-]*UP|BONUS)\s*$", re.I)
ANSWER_HEADER = re.compile(r"^\s*ANSWER\s*:\s*(.*)$", re.I)
CHOICE_HEADER = re.compile(r"^\s*([WXYZ])\s*[).]\s*(.*)$", re.I)
NOISE_HEADER = re.compile(
    r"^(?:ROUND\s+\d+|HIGH SCHOOL ROUND\s+\d+\s+PAGE\s+\d+|"
    r"20\d\d\s+NSB.*?PAGE\s+\d+|20\d\d\s+.*?QUESTIONS\s+PAGE\s+\d+|"
    r"\s*PAGE\s+\d+|[~_\-]{5,})$", re.I)


def clean_pdf_line(line):
    line = line.replace("\u00ad", "").replace("\u200b", "").replace("\ufeff", "")
    line = re.sub(r"[\u0000-\u0008\u000b-\u001f]", "", line)
    return clean_cell(line)


def parse_doe_pdf(data, meta):
    """Return (questions, issue_summary, page_count); no guessed answers.

    Parse printed TOSS-UP/BONUS sections, numbered questions, choices and answer
    blocks. Keep raw formula text as extracted; flag complex/suspect cases.
    """
    import fitz
    doc = fitz.open(stream=data, filetype="pdf")
    lines = []
    for page_index, page in enumerate(doc):
        raw = page.get_text("text", sort=True)
        for line in raw.splitlines():
            line = clean_pdf_line(line)
            if line and not NOISE_HEADER.fullmatch(line):
                lines.append((line, page_index + 1))
    out, problems = [], []
    current = None
    kind = None
    doc_round = meta.get("round", "")
    pdf_name = unquote(Path(urlsplit(meta["url"]).path).name)
    stem = f"doe-set{meta['set']}-" + hashlib.sha1(meta["url"].encode()).hexdigest()[:10]

    def flush():
        nonlocal current
        if current is None:
            return
        body = current["body"]
        qparts, aparts, choices = [], [], {key: "" for key in "wxyz"}
        in_answer = False
        active_choice = None
        for line in body:
            answer_match = ANSWER_HEADER.match(line)
            if answer_match:
                in_answer = True
                active_choice = None
                if answer_match.group(1).strip():
                    aparts.append(answer_match.group(1).strip())
                continue
            if in_answer:
                aparts.append(line)
                continue
            choice_match = CHOICE_HEADER.match(line)
            if choice_match and current["format"].lower().startswith("multiple"):
                active_choice = choice_match.group(1).lower()
                choices[active_choice] = choice_match.group(2).strip()
            elif active_choice:
                choices[active_choice] = clean_cell(choices[active_choice] + " " + line)
            else:
                qparts.append(line)
        text = clean_cell(" ".join(qparts))
        answer = clean_cell(" ".join(aparts))
        issues = []
        if not text or len(text) < 12:
            issues.append("Empty or unusually short question")
        if not answer:
            issues.append("Missing answer")
        if current["format"] == "Multiple Choice" and sum(bool(x) for x in choices.values()) != 4:
            issues.append("Missing multiple-choice options")
        if re.search(r"\b(?:figure|diagram|image|following graph|pictured|shown below)\b", text, re.I):
            issues.append("May reference a diagram; verify PDF")
        if text and answer:
            record = {
                "id": f"{stem}-{current['kind'].lower()}-{current['number']}",
                "category": canonical_category(current["category"]),
                "type": "Toss-up" if current["kind"] == "TOSSUP" else "Bonus",
                "format": current["format"], "number": current["number"],
                "question": text, "answer": answer, **{f"choice_{k}": v for k, v in choices.items()},
                "year": (re.search(r"(?:19|20)\d{2}", pdf_name).group(0) if re.search(r"(?:19|20)\d{2}", pdf_name) else DOE_YEAR.get(meta["set"], "Unknown")),
                "round": doc_round or "Unknown", "set": str(meta["set"]),
                "source_file": f"DOE Sample Set {meta['set']}/{pdf_name}",
                "source_page": str(current["page"]),
                "source_url": meta["url"], "source": "DOE NSB High School Sample Questions",
                "needs_review": "true" if issues else "false", "review_reasons": "; ".join(issues)
            }
            out.append(record)
        if issues:
            problems.append(f"{current['kind']} #{current['number']}: {'; '.join(issues)}")
        current = None

    for text, page in lines:
        # ROUND headings may provide missing metadata.
        rm = re.fullmatch(r"\s*ROUND\s+(\d+)\s*", text, re.I)
        if rm:
            doc_round = rm.group(1)
            continue
        # Suppress footers, page decorations and round labels.
        if NOISE_HEADER.fullmatch(text):
            continue
        km = KIND_HEADER.match(text)
        if km:
            flush()
            kind = "TOSSUP" if "TOSS" in km.group(1).upper() else "BONUS"
            continue
        hm = QUESTION_HEADER.match(text)
        if hm and (kind is not None or current is not None):
            flush()
            current = {"number": hm.group("number"), "kind": kind or "TOSSUP",
                       "category": hm.group("category"),
                       "format": "Multiple Choice" if "multiple" in hm.group("format").lower() else "Short Answer",
                       "page": page, "body": [hm.group("rest")] if hm.group("rest").strip() else []}
            continue
        if current is not None:
            current["body"].append(text)
    flush()
    page_count = len(doc)
    doc.close()
    # Older sets occasionally have header/footer variants: retain warning rather than claiming completeness.
    if not lines:
        problems.append("No extractable PDF text (scanned PDF or unsupported encoding)")
    if len(out) < 15:
        problems.append(f"Only {len(out)} answered questions detected; inspect original PDF")
    return out, problems, page_count


def download_doe_pdf(meta, cache_dir):
    import requests
    name = f"set{meta['set']:02d}_" + hashlib.sha1(meta["url"].encode()).hexdigest()[:12] + ".pdf"
    path = cache_dir / name
    if path.exists() and path.stat().st_size > 1000:
        data = path.read_bytes()
    else:
        last_err = None
        for attempt in range(3):
            try:
                resp = requests.get(meta["url"], timeout=(15, 65),
                                    headers={"User-Agent": "ScienceBowlPracticeTrainer/1.0"})
                resp.raise_for_status()
                data = resp.content
                if not data.startswith(b"%PDF"):
                    raise ValueError("URL did not return a PDF")
                temp = path.with_suffix(".part")
                temp.write_bytes(data)
                temp.replace(path)
                break
            except Exception as e:
                last_err = e
                time.sleep(1.5 * (attempt + 1))
        else:
            raise RuntimeError(f"PDF download failed: {last_err}")
    return data


def write_csv(path, records, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    temp.replace(path)


def import_doe_all(progress=None):
    """On-demand import; writes a separate merged supplemental bank + audit log."""
    import requests
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import fitz  # raise a readable install error in UI if missing
    from bs4 import BeautifulSoup
    DOE_CACHE.mkdir(parents=True, exist_ok=True)
    html = requests.get(DOE_PAGE, timeout=(15, 40),
                        headers={"User-Agent": "Mozilla/5.0 ScienceBowlTrainer"})
    html.raise_for_status()
    links = get_doe_links(html.text)
    if not links:
        raise RuntimeError("The DOE page returned no round PDF links; source layout may have changed.")
    previous = read_csv(DOE_FILE) if DOE_FILE.exists() else []
    # Preserve successful previous imports across failures and reruns.
    existing = {str(q["id"]): q for q in previous if q.get("id")}
    report = []
    num_done = 0

    def one(meta):
        try:
            data = download_doe_pdf(meta, DOE_CACHE)
            parsed, issues, pages = parse_doe_pdf(data, meta)
            if not parsed:
                raise ValueError("No complete question/answer pairs recognized")
            return meta, parsed, issues, pages, "ok"
        except Exception as exc:
            return meta, [], [str(exc)], 0, "error"

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(one, x) for x in links]
        for future in as_completed(futures):
            meta, parsed, issues, pages, status = future.result()
            for q in parsed:
                existing[q["id"]] = q
            report.append({"set": meta["set"], "round": meta["round"],
                           "url": meta["url"], "status": status,
                           "questions": len(parsed), "pages": pages,
                           "warnings": " | ".join(issues[:15])[:2000]})
            num_done += 1
            if progress is not None:
                progress(num_done, len(links), len(existing), meta)
            if num_done % 15 == 0:
                write_csv(DOE_FILE, list(existing.values()), BANK_COLUMNS)
    write_csv(DOE_FILE, list(existing.values()), BANK_COLUMNS)
    write_csv(DOE_REPORT, sorted(report, key=lambda x: (int(x["set"]), int(x["round"] or 0))),
              ["set", "round", "url", "status", "questions", "pages", "warnings"])
    return len(links), len(existing), sum(r["status"] == "error" for r in report)

# -----------------------------------------------------------------------------
# APPLICATION STATE + DATABASE
# -----------------------------------------------------------------------------
PROGRESS_FILE = BASE / "practice_progress.json"
HISTORY_FILE = BASE / "practice_history.json"
BOOKMARK_FILE = BASE / "practice_bookmarks.json"
GENERATED_FRONTEND = BASE / ".science_bowl_player"
POINTS = {"TOSSUP": 4, "BONUS": 10}
PERSISTED_WIDGETS = ["practice_categories", "practice_types", "practice_years",
                     "practice_pool", "practice_count", "practice_flagged", "speed_widget"]


@st.cache_resource
def file_lock():
    return threading.RLock()


def read_csv(path):
    # The second pass handles CSVs that were re-saved by Excel on Windows.
    for encoding, errors in (("utf-8-sig", "strict"), ("cp1252", "replace")):
        try:
            with path.open("r", encoding=encoding, errors=errors, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
        except (OSError, csv.Error):
            break
    return []


@st.cache_data(show_spinner=False)
def row_count(path_str, mtime_ns):
    return len(read_csv(Path(path_str)))


def count_of(path):
    return row_count(str(path), path.stat().st_mtime_ns)


@st.cache_data(show_spinner=False)
def load_all_questions(paths_and_mtimes):
    # Primary user archive always wins where a question is identical.
    result, used_ids, seen_fingerprints = [], set(), set()
    for path_str, _mtime in paths_and_mtimes:
        for index, row in enumerate(read_csv(Path(path_str))):
            row = dict(row)
            if not clean_cell(row.get("question")) or not clean_cell(row.get("answer")):
                continue
            uid = clean_cell(row.get("id")) or f"{Path(path_str).stem}-row-{index}"
            if uid in used_ids:
                uid = uid + "-" + hashlib.sha1((str(index) + path_str).encode()).hexdigest()[:8]
            fp = fingerprint(row)
            if fp in seen_fingerprints:
                continue
            used_ids.add(uid)
            seen_fingerprints.add(fp)
            row["_id"] = uid
            row["category"] = canonical_category(row.get("category"))
            row.setdefault("source", "Your existing collection" if Path(path_str).name == "questions.csv" else "DOE samples")
            result.append(row)
    return result


def load_json(path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return default
    except ValueError:
        # Keep a copy of a damaged file so the next save cannot wipe it out.
        path.replace(path.with_name(f"{path.name}.damaged-{int(time.time())}"))
        return default
    return value if isinstance(value, type(default)) else default


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def text_field(q, key, default="Unknown"):
    return clean_cell(q.get(key)) or default


def md(value):
    """Show question text literally, so $, * and _ in formulas are not reformatted."""
    return re.sub(r"([\\`*_$\[\]<>#~|])", r"\\\1", str(value or ""))


def kind_of(q):
    typ = text_field(q, "type").casefold()
    return "BONUS" if "bonus" in typ else "TOSSUP"


def format_of(q):
    fmt = text_field(q, "format").casefold()
    return "MULTIPLE CHOICE" if "multiple" in fmt or any(clean_cell(q.get("choice_"+c)) for c in "wxyz") else "SHORT ANSWER"


def options_of(q):
    return [{"letter": c.upper(), "text": clean_cell(q.get("choice_"+c))}
            for c in "wxyz" if clean_cell(q.get("choice_"+c))]


def clean_history_entry(row):
    out = dict(row)
    out["category"] = canonical_category(out.get("category"))
    return out


def load_history():
    return [clean_history_entry(r) for r in load_json(HISTORY_FILE, []) if isinstance(r, dict)]


def initialize():
    if "history" not in st.session_state:
        with file_lock():
            st.session_state.history = load_history()
            st.session_state.progress = load_json(PROGRESS_FILE, {})
            st.session_state.bookmarks = load_json(BOOKMARK_FILE, {})
    defaults = {"queue": [], "position": 0, "session_id": uuid.uuid4().hex,
                "last_result": None, "speed_widget": 3.0, "page": "Practice"}
    for name, value in defaults.items():
        if name not in st.session_state:
            st.session_state[name] = value
    # Streamlit forgets widget values when you leave a page unless they are re-saved.
    for name in PERSISTED_WIDGETS:
        if name in st.session_state:
            st.session_state[name] = st.session_state[name]


def create_session(selected):
    if not selected:
        st.warning("No matching questions found. Try widening your filters.")
        return
    st.session_state.queue = list(selected)
    st.session_state.position = 0
    st.session_state.session_id = uuid.uuid4().hex
    st.session_state.last_result = None
    st.session_state.pending_page = "Practice"
    st.rerun()


def random_session(pool, count):
    create_session(random.sample(pool, min(count, len(pool))))


def practice_one(q):
    create_session([q])


def move_next():
    st.session_state.position += 1
    st.session_state.last_result = None
    st.rerun()


def mark_bookmark(q):
    id_ = q["_id"]
    with file_lock():
        bookmarks = load_json(BOOKMARK_FILE, {})
        if id_ in st.session_state.bookmarks:
            bookmarks.pop(id_, None)
        else:
            bookmarks[id_] = True
        save_json(BOOKMARK_FILE, bookmarks)
    st.session_state.bookmarks = bookmarks


def record_attempt(event, q, pos, instance_id):
    if not isinstance(event, dict) or event.get("event") != "graded":
        return False
    if event.get("question_id") != q["_id"] or event.get("instance_id") != instance_id:
        return False
    if st.session_state.last_result and st.session_state.last_result.get("position") == pos:
        return False
    event_id = str(event.get("event_id") or "")
    if not event_id or any(h.get("event_id") == event_id for h in st.session_state.history):
        return False
    status = str(event.get("status") or "incorrect")
    if status not in {"correct", "incorrect", "timeout", "skipped"}:
        status = "incorrect"
    correct = event.get("correct") is True and status == "correct"

    def num(name, cap):
        try:
            return round(max(0, min(cap, float(event.get(name) or 0))), 2)
        except (TypeError, ValueError):
            return 0.0

    item = {
        "event_id": event_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "session_id": st.session_state.session_id,
        "question_id": q["_id"],
        "category": text_field(q, "category"),
        "type": kind_of(q), "format": format_of(q),
        "year": text_field(q, "year"), "round": text_field(q, "round"),
        "question": q.get("question", ""), "official_answer": q.get("answer", ""),
        "your_answer": str(event.get("your_answer") or "")[:2000],
        "correct": correct, "status": status,
        "buzz_percent": num("buzz_percent", 100),
        "response_seconds": num("response_seconds", 1800),
        "answered_after_read": event.get("answered_after_read") is True,
        "source_file": q.get("source_file", ""),
        "source_url": q.get("source_url", "")
    }
    # Re-read before writing so a second open tab does not erase earlier attempts.
    with file_lock():
        history = load_history()
        history.append(item)
        save_json(HISTORY_FILE, history)
        progress = load_json(PROGRESS_FILE, {})
        record = progress.setdefault(q["_id"], {"seen": 0, "correct": 0, "incorrect": 0})
        record["seen"] = int(record.get("seen", 0)) + 1
        key = "correct" if correct else "incorrect"
        record[key] = int(record.get(key, 0)) + 1
        save_json(PROGRESS_FILE, progress)
    st.session_state.history = history
    st.session_state.progress = progress
    st.session_state.last_result = {**item, "position": pos}
    return True


def question_stats(question_id, history, progress):
    matching = [h for h in history if str(h.get("question_id")) == str(question_id)]
    totals = progress.get(question_id, {})
    attempts = max(int(totals.get("seen", 0)), len(matching))
    correct = max(int(totals.get("correct", 0)), sum(h.get("correct") is True for h in matching))
    buzzes = [float(h.get("buzz_percent", 0)) for h in matching if h.get("status") != "skipped"]
    return {"attempts": attempts, "correct": correct,
            "missed": max(0, attempts-correct),
            "accuracy": round(100*correct/attempts, 1) if attempts else None,
            "average_buzz": round(sum(buzzes)/len(buzzes), 1) if buzzes else None,
            "last_attempt": matching[-1].get("timestamp_utc", "") if matching else ""}


def build_analytics(questions, history, progress):
    lookup = {q["_id"]: q for q in questions}
    history_ids = defaultdict(list)
    for h in history:
        history_ids[str(h.get("question_id") or "")].append(h)
    totals = defaultdict(lambda: {"attempts": 0, "correct": 0, "buzzes": [], "times": [], "timeouts": 0, "unique": 0})
    for question_id in set(progress) | set(history_ids):
        q = lookup.get(question_id)
        events = history_ids.get(question_id, [])
        if q:
            cat = canonical_category(q.get("category"))
        elif events:
            cat = canonical_category(events[-1].get("category"))
        else:
            continue  # historical totals for unavailable question cannot be assigned a subject
        ps = progress.get(question_id) or {}
        a = max(int(ps.get("seen", 0)), len(events))
        c = max(int(ps.get("correct", 0)), sum(h.get("correct") is True for h in events))
        if not a:
            continue
        t = totals[cat]
        t["attempts"] += a
        t["correct"] += min(a, c)
        t["unique"] += 1
        for event in events:
            if event.get("status") == "timeout":
                t["timeouts"] += 1
            if event.get("status") not in {"skipped", None}:
                try:
                    t["buzzes"].append(float(event.get("buzz_percent", 0)))
                    t["times"].append(float(event.get("response_seconds", 0)))
                except (TypeError, ValueError):
                    pass
    result = []
    for category, t in totals.items():
        n=t["attempts"]
        result.append({"Subject": category, "Attempts": n, "Correct": t["correct"],
                       "Missed": n-t["correct"], "Accuracy (%)": round(t["correct"]*100/n, 1),
                       "Questions seen": t["unique"],
                       "Avg buzz (%)": round(sum(t["buzzes"])/len(t["buzzes"]), 1) if t["buzzes"] else None,
                       "Avg answer time (s)": round(sum(t["times"])/len(t["times"]), 1) if t["times"] else None,
                       "Timeouts": t["timeouts"]})
    return sorted(result, key=lambda s: (-s["Attempts"], s["Subject"]))


def history_csv(rows):
    buf = io.StringIO()
    if not rows:
        return b""
    cols = list(dict.fromkeys(k for row in rows for k in row))
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def question_google_url(question):
    return "https://www.google.com/search?q=" + quote_plus(clean_cell(question)[:1500])


def question_details(q, *, show_actions=True, show_answer=True, row_key="card", history=None):
    st.markdown(f"**{md(text_field(q, 'category'))} · {kind_of(q)} · {format_of(q)}**")
    st.markdown(md(q.get("question", "")))
    opts = options_of(q)
    if opts:
        for o in opts:
            st.markdown(f"**{o['letter']})** {md(o['text'])}")
    if show_answer:
        st.markdown("**Official answer**")
        st.success(md(q.get("answer")) or "Answer unavailable")
    if history:
        stats = question_stats(q["_id"], history, st.session_state.progress)
        st.caption(f"Lifetime: {stats['attempts']} attempts · {stats['correct']} correct · {stats['missed']} missed · "
                   f"Average buzz: {str(stats['average_buzz'])+'%' if stats['average_buzz'] is not None else '—'}")
    if show_actions:
        c1, c2, c3 = st.columns(3)
        if c1.button("▶ Practice this", key=f"{row_key}_practice_{q['_id']}", width="stretch"):
            practice_one(q)
        label = "★ Bookmarked" if q["_id"] in st.session_state.bookmarks else "☆ Bookmark"
        if c2.button(label, key=f"{row_key}_bookmark_{q['_id']}", width="stretch"):
            mark_bookmark(q)
            st.rerun()
        c3.link_button("🔎 Search Google", question_google_url(q.get("question", "")), width="stretch")
    info = []
    for col, name in [("year", "Year"), ("set", "Set"), ("round", "Round"),
                      ("number", "Number"), ("source_file", "Source"), ("source_page", "Page")]:
        if clean_cell(q.get(col)):
            info.append(f"{name}: {clean_cell(q[col])}")
    if info:
        st.caption(md(" · ".join(info)))
    if str(q.get("source_url", "")).startswith("https://science.osti.gov/"):
        st.markdown(f"[View original DOE PDF]({q['source_url']})")
    if is_flagged(q):
        st.warning("Extraction review: " + text_field(q, "review_reasons", "Verify against PDF"))


def is_flagged(q):
    return str(q.get("needs_review", "")).lower() in ("true", "1", "yes")

# -----------------------------------------------------------------------------
# APP UI
# -----------------------------------------------------------------------------
APP_CSS = """
<style>
.block-container{max-width:1100px;padding-top:3.5rem}
.hero{border-radius:20px;padding:22px 28px;margin-bottom:8px;color:#fff;
 background:linear-gradient(120deg,#312e81,#4f46e5 55%,#0e7490)}
.hero h1{color:#fff;margin:0;padding:0;font-size:2rem}
.hero p{margin:4px 0 0;opacity:.9}
[data-testid="stMetric"]{border:1px solid rgba(128,138,170,.28);border-radius:14px;padding:12px 16px;
 background:rgba(99,102,241,.06)}
[data-testid="stExpander"] details{border-radius:14px}
.stButton>button,.stDownloadButton>button,.stLinkButton>a{border-radius:11px;font-weight:600;transition:transform .1s}
.stButton>button:hover,.stDownloadButton>button:hover,.stLinkButton>a:hover{transform:translateY(-1px)}
.score{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.score div{border:1px solid rgba(128,138,170,.28);border-radius:12px;padding:8px 10px;text-align:center;
 background:rgba(99,102,241,.06)}
.score span{display:block;font-size:.72rem;opacity:.7}.score b{font-size:1.25rem;white-space:nowrap}
</style>
"""
PAGE_LABELS = {"Practice": "🎯 Practice", "Question bank": "🔎 Question bank",
               "History & analytics": "📊 History & analytics",
               "Import local PDFs": "📂 Import local PDFs", "Import DOE questions": "⬇️ Import DOE questions"}


def persistent_multiselect(container, label, options, key):
    """Starts with everything selected, remembers choices, and adds newly imported values."""
    known = st.session_state.get(f"{key}_known", [])
    if key not in st.session_state:
        st.session_state[key] = list(options)
    else:
        kept = [v for v in st.session_state[key] if v in options]
        st.session_state[key] = kept + [v for v in options if v not in known and v not in kept]
    st.session_state[f"{key}_known"] = list(options)
    return container.multiselect(label, options, key=key)


def prepare_reader():
    GENERATED_FRONTEND.mkdir(parents=True, exist_ok=True)
    file = GENERATED_FRONTEND / "index.html"
    if not file.exists() or file.read_text(encoding="utf-8") != FRONTEND_HTML:
        file.write_text(FRONTEND_HTML, encoding="utf-8")
    return components.declare_component("science_bowl_embedded_reader_pro_v4", path=str(GENERATED_FRONTEND))


st.set_page_config(page_title="Science Bowl Trainer Pro", page_icon="🧪", layout="wide")
try:  # indigo accent in both light and dark mode; a theme you set yourself takes priority
    if st.config.get_option("theme.primaryColor") is None:
        for mode in ("light", "dark"):
            if st.config.get_option(f"theme.{mode}.primaryColor") is None:
                st.config.set_option(f"theme.{mode}.primaryColor", "#4f46e5")
except Exception:  # older Streamlit versions keep their default accent
    pass
st.markdown(APP_CSS, unsafe_allow_html=True)
reader = prepare_reader()
initialize()

primary = BASE / "output" / "questions.csv"
sources = [p for p in (primary, DOE_FILE) if p.exists()]
questions = load_all_questions(tuple((str(p), p.stat().st_mtime_ns) for p in sources)) if sources else []
lookup = {q["_id"]: q for q in questions}
# First-run convenience: open the local PDF importer when the bank is empty.
if not questions and st.session_state.page == "Practice" and "pending_page" not in st.session_state:
    st.session_state.page = "Import local PDFs"
if "pending_page" in st.session_state:
    st.session_state.page = st.session_state.pop("pending_page")

with st.sidebar:
    st.radio("Navigation", list(PAGE_LABELS), format_func=PAGE_LABELS.get, key="page")
    st.divider()
    st.caption(f"**{len(questions):,} questions loaded**")
    if primary.exists():
        st.caption(f"Your collection: {count_of(primary):,} raw records")
    if DOE_FILE.exists():
        st.caption(f"DOE imported: {count_of(DOE_FILE):,} raw records")
    st.caption("Practice data is saved next to the app.")

attempts = sum(int(p.get("seen", 0)) for p in st.session_state.progress.values() if isinstance(p, dict))
correct_total = sum(int(p.get("correct", 0)) for p in st.session_state.progress.values() if isinstance(p, dict))
in_session = (st.session_state.page == "Practice"
              and st.session_state.position < len(st.session_state.queue))
if not in_session:  # keep the screen focused while a student is answering
    st.markdown('<div class="hero"><h1>🧪 Science Bowl Trainer</h1>'
                '<p>Buzz in, beat the clock, and turn missed questions into points.</p></div>',
                unsafe_allow_html=True)
    metrics = st.columns(4)
    metrics[0].metric("Attempts", f"{attempts:,}")
    metrics[1].metric("Correct", f"{correct_total:,}")
    metrics[2].metric("Accuracy", f"{correct_total/attempts:.1%}" if attempts else "—")
    metrics[3].metric("Question bank", f"{len(questions):,}")

if st.session_state.page == "Import local PDFs":
    st.subheader("📂 Import your local Science Bowl PDFs")
    st.write("Copy your **PDFs, DOCX, TXT or Markdown** files into the **`input`** folder, "
             "then click **Extract files into question bank**. "
             "Subfolders are supported, so you can copy your entire downloaded archive at once.")
    st.code(str(BASE / "input"), language="text")
    local_input = BASE / "input"
    local_input.mkdir(parents=True, exist_ok=True)
    local_files = [f for f in local_input.rglob("*") if f.is_file() and f.suffix.lower() in {".pdf", ".docx", ".txt", ".md"}]
    local_pdfs = sum(f.suffix.lower() == ".pdf" for f in local_files)
    col1, col2, col3 = st.columns(3)
    col1.metric("PDF files", f"{local_pdfs:,}")
    col2.metric("Other supported files", f"{len(local_files) - local_pdfs:,}")
    col3.metric("Already extracted", f"{count_of(primary):,}" if primary.exists() else "0")
    extractor = BASE / "extract_science_bowl.py"
    if not extractor.exists():
        st.error("`extract_science_bowl.py` is missing. Put it in the same folder as `app.py` to enable extraction.")
    if not local_files:
        st.warning("No supported files found in `input/`. Copy your PDFs there before extracting.")
    st.caption("The extractor creates `output/questions.csv` and audit reports. "
               "It does **not** delete or reset your saved practice history or progress. "
               "But changing the input filenames or folder layout can change question IDs, "
               "so preserve the folder structure when re-importing.")
    if st.button("⚙ Extract files into question bank", type="primary",
                 disabled=not local_files or not extractor.exists(), width="stretch"):
        succeeded = False
        with st.spinner(f"Extracting questions from {len(local_files):,} files…"):
            try:
                result = subprocess.run(
                    [sys.executable, str(extractor),
                     "--input", str(local_input), "--output", str(BASE / "output")],
                    cwd=str(BASE), capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=7200, check=False
                )
                st.session_state["local_import_log"] = (result.stdout + "\n" + result.stderr)[-24000:]
                succeeded = result.returncode == 0
                st.session_state["local_import_success"] = succeeded
                if not succeeded:
                    st.error("Extraction failed. Expand the log below for details.")
            except subprocess.TimeoutExpired:
                st.error("Extraction exceeded the two-hour limit. Try smaller batches and check PDFs for corruption.")
            except Exception as exc:
                st.error(f"Could not start extractor: {type(exc).__name__}: {exc}")
        if succeeded:
            st.cache_data.clear()
            st.rerun()
    if "local_import_success" in st.session_state:
        if st.session_state.local_import_success:
            st.success("Local import finished. Open **Question bank** to browse or **Practice** to train.")
        if st.session_state.get("local_import_log"):
            with st.expander("Show last extraction log"):
                st.code(st.session_state.local_import_log, language="text")
    local_report = BASE / "output" / "file_report.csv"
    review_report = BASE / "output" / "questions_needing_review.csv"
    summary_file = BASE / "output" / "summary.json"
    if summary_file.exists():
        st.subheader("Last extraction summary")
        summary = load_json(summary_file, {})
        c1, c2, c3 = st.columns(3)
        c1.metric("Questions extracted", f"{int(summary.get('questions_extracted',0)):,}")
        c2.metric("Questions flagged for review", f"{int(summary.get('questions_needing_review',0)):,}")
        c3.metric("Files scanned", f"{int(summary.get('total_files_seen',0)):,}")
    if local_report.exists():
        audit = read_csv(local_report)
        anomalies = [r for r in audit if r.get("status") != "parsed" or clean_cell(r.get("details"))]
        if anomalies:
            st.warning(f"{len(anomalies)} files need attention or have extraction warnings. "
                       "Check the audit before assuming all questions were imported.")
            with st.expander("Files with warnings or errors"):
                st.dataframe(pd.DataFrame(anomalies), hide_index=True, width="stretch")
        st.download_button("Download file audit CSV", local_report.read_bytes(),
                           file_name="file_report.csv", mime="text/csv")
    if review_report.exists():
        st.download_button("Download questions needing review", review_report.read_bytes(),
                           file_name="questions_needing_review.csv", mime="text/csv")
    if primary.exists():
        st.download_button("Download local question bank CSV", primary.read_bytes(),
                           file_name="questions.csv", mime="text/csv")
    st.stop()

if st.session_state.page == "Import DOE questions":
    st.subheader("Import official DOE high-school sample sets")
    st.write("Import all round PDFs linked from the Department of Energy's **High School Sample Questions** page. "
             "The importer extracts question text, answer keys, subject, round type and options, "
             "while retaining a link to each original PDF.")
    st.link_button("Open the original DOE question index ↗", DOE_PAGE)
    st.warning("Some official sample answers are outdated, as DOE itself cautions. "
               "PDF parsing can also misread formulas, diagrams and uncommon layouts. "
               "Check the import report and source PDFs before trusting unfamiliar answers.")
    st.info("Install dependencies once in your VS Code terminal: "
            "`py -m pip install --upgrade streamlit pandas requests beautifulsoup4 pymupdf`")
    st.write("The import downloads **hundreds of PDFs**, so it can take several minutes. "
             "PDFs are cached; interrupted imports can be retried without starting from scratch. "
             "Your existing `output/questions.csv` is never changed.")
    if "doe_message" in st.session_state:
        st.success(st.session_state.pop("doe_message"))
    if st.button("⬇ Import / resume all DOE sample rounds", type="primary"):
        bar = st.progress(0)
        progress_text = st.empty()
        def import_update(done, total, accumulated, meta):
            bar.progress(done/total)
            progress_text.caption(f"Processed {done}/{total} PDFs · {accumulated:,} questions · "
                                  f"Latest: Set {meta['set']}, Round {meta['round'] or '?'}")
        try:
            total_files, total_questions, failed = import_doe_all(import_update)
            st.session_state.doe_message = (
                f"Processed {total_files} PDF links. Imported {total_questions:,} question records; "
                f"{failed} PDFs failed to import. See the report below.")
            st.cache_data.clear()
            st.rerun()
        except ImportError as exc:
            st.error(f"A Python dependency is missing: {exc}. Run the pip command above.")
        except Exception as exc:
            st.error(f"Import could not finish: {exc}")
    if DOE_REPORT.exists():
        st.subheader("Last import audit")
        audit = read_csv(DOE_REPORT)
        errors = [r for r in audit if r.get("status") == "error" or clean_cell(r.get("warnings"))]
        st.write(f"**{len(audit)} files checked · {len([r for r in audit if r.get('status')=='error'])} errors "
                 f"· {len(errors)} files with warnings/errors**")
        with st.expander("See file-by-file report", expanded=False):
            st.dataframe(pd.DataFrame(audit), width="stretch", hide_index=True)
        st.download_button("Download import audit CSV", DOE_REPORT.read_bytes(),
                           file_name="doe_import_report.csv", mime="text/csv")
    if DOE_FILE.exists():
        st.download_button("Download extracted DOE question CSV", DOE_FILE.read_bytes(),
                           file_name="doe_hs_questions.csv", mime="text/csv")
    st.stop()

if not questions:
    st.info("No questions loaded yet. Copy your PDFs into `input/`, then open **Import local PDFs** in the sidebar to extract them. You can also import the DOE sample sets separately.")
    st.stop()

if st.session_state.page == "Question bank":
    st.subheader("🔎 Search the question bank")
    search = st.text_input("Search question text, official answers, or source", placeholder="e.g. mitochondria, angular momentum, periodic table, Maxwell...")
    filter_cols = st.columns([2, 1, 1, 1])
    subjects = sorted({text_field(q,"category") for q in questions})
    sub = filter_cols[0].multiselect("Subjects", subjects, default=subjects)
    typ = filter_cols[1].selectbox("Type", ["All", "TOSSUP", "BONUS"])
    fmt = filter_cols[2].selectbox("Format", ["All", "MULTIPLE CHOICE", "SHORT ANSWER"])
    status = filter_cols[3].selectbox("Practice status", ["All", "Missed", "Not attempted", "Bookmarked", "Flagged"])
    src_choices = sorted({text_field(q, "source", "Unspecified") for q in questions})
    with st.expander("More search filters"):
        selected_sources = st.multiselect("Sources", src_choices, default=src_choices)
        all_years = sorted({text_field(q,"year") for q in questions})
        selected_years = st.multiselect("Years", all_years, default=all_years)
        search_answers = st.checkbox("Search within official answers", value=True)
    term = search.casefold().strip()
    filtered = []
    for q in questions:
        if text_field(q, "category") not in sub or text_field(q, "source", "Unspecified") not in selected_sources:
            continue
        if text_field(q,"year") not in selected_years or (typ != "All" and kind_of(q) != typ) or (fmt != "All" and format_of(q) != fmt):
            continue
        stats = st.session_state.progress.get(q["_id"], {})
        if status == "Missed" and int(stats.get("incorrect", 0)) <= 0:
            continue
        if status == "Not attempted" and int(stats.get("seen", 0)) > 0:
            continue
        if status == "Bookmarked" and q["_id"] not in st.session_state.bookmarks:
            continue
        if status == "Flagged" and not is_flagged(q):
            continue
        if term:
            columns = [q.get("question") or "", q.get("source_file") or "", q.get("category") or ""]
            columns += [o["text"] for o in options_of(q)]
            if search_answers:
                columns.append(q.get("answer") or "")
            if term not in " ".join(columns).casefold():
                continue
        filtered.append(q)
    st.caption(f"{len(filtered):,} matching questions")
    a, b = st.columns(2)
    if a.button("▶ Practice a random 20 from results", type="primary", disabled=not filtered, width="stretch"):
        random_session(filtered, 20)
    if b.button("★ Practice bookmarked results", disabled=not any(q["_id"] in st.session_state.bookmarks for q in filtered), width="stretch"):
        pool = [q for q in filtered if q["_id"] in st.session_state.bookmarks]
        create_session(random.sample(pool, min(50, len(pool))))
    if filtered:
        page_size = 15
        total_pages = max(1, (len(filtered)+page_size-1)//page_size)
        if st.session_state.get("bank_page", 1) > total_pages:
            st.session_state.bank_page = 1
        current_page = st.number_input(f"Results page (of {total_pages})", min_value=1,
                                       max_value=total_pages, key="bank_page")
        from_index = (int(current_page)-1)*page_size
        for i, q in enumerate(filtered[from_index:from_index+page_size], start=from_index+1):
            preview = clean_cell(q.get("question"))
            title = f"{i}. {text_field(q, 'category')} · {kind_of(q)} · {preview[:105]}{'…' if len(preview)>105 else ''}"
            with st.expander(md(title)):
                question_details(q, row_key="search", history=st.session_state.history)
    st.stop()

if st.session_state.page == "History & analytics":
    history = st.session_state.history
    tab_subjects, tab_missed, tab_history = st.tabs(["📊 By subject", "🔁 Missed questions", "📜 All attempts"])
    stats = build_analytics(questions, history, st.session_state.progress)
    with tab_subjects:
        if stats:
            frame = pd.DataFrame(stats)
            weakest = min(stats, key=lambda s: s["Accuracy (%)"])
            st.info(f"Focus area: **{md(weakest['Subject'])}** at {weakest['Accuracy (%)']}% accuracy.")
            weak_pool = [q for q in questions if text_field(q, "category") == weakest["Subject"] and not is_flagged(q)]
            if st.button("▶ Drill 10 from this subject", type="primary", disabled=not weak_pool):
                random_session(weak_pool, 10)
            st.bar_chart(frame.set_index("Subject")[["Accuracy (%)"]], color="#4f46e5")
            st.dataframe(frame, width="stretch", hide_index=True, column_config={
                "Accuracy (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%")})
            st.caption("Lifetime accuracy combines your existing progress file with detailed recorded attempts. "
                       "Buzz and response-time statistics use detailed saved attempts only.")
        else:
            st.info("Complete a few questions to populate subject statistics.")

    with tab_missed:
        missed_ids = set()
        for qid, record in st.session_state.progress.items():
            if isinstance(record, dict) and int(record.get("incorrect", 0)):
                missed_ids.add(qid)
        for row in history:
            if row.get("status") in {"incorrect", "timeout", "skipped"}:
                missed_ids.add(str(row.get("question_id")))
        missed_q = [lookup[id_] for id_ in missed_ids if id_ in lookup]
        missed_q.sort(key=lambda q: max((h.get("timestamp_utc", "") for h in history if h.get("question_id") == q["_id"]), default=""), reverse=True)
        if missed_q:
            cols = st.columns([3, 2, 2])
            missed_subjects = sorted({text_field(q, "category") for q in missed_q})
            review_cats = cols[0].multiselect("Missed subjects", missed_subjects, default=missed_subjects)
            latest_only = cols[1].checkbox("Still getting wrong", value=False,
                                          help="Only show questions whose latest saved attempt was incorrect, skipped or timed out")
            limit_cards = cols[2].selectbox("Show", [10, 25, 50, 100], index=1)
            missed_list = []
            for q in missed_q:
                if text_field(q,"category") not in review_cats:
                    continue
                events = [h for h in history if h.get("question_id") == q["_id"]]
                if latest_only and events and events[-1].get("status") == "correct":
                    continue
                missed_list.append(q)
            st.caption(f"{len(missed_list):,} missed questions match your filters")
            if st.button("▶ Review 20 missed questions", disabled=not missed_list):
                create_session(random.sample(missed_list, min(20, len(missed_list))))
            for index, q in enumerate(missed_list[:limit_cards], start=1):
                events = [e for e in history if e.get("question_id") == q["_id"]]
                stats = question_stats(q["_id"], history, st.session_state.progress)
                preview = clean_cell(q.get("question", ""))
                with st.expander(md(f"{index}. {text_field(q, 'category')} · {stats['missed']} missed / {stats['attempts']} attempts · {preview[:85]}…")):
                    question_details(q, row_key="missed", history=history)
                    if events:
                        st.markdown("**Your previous answers and performance**")
                        for h in reversed(events[-12:]):
                            when = str(h.get("timestamp_utc", "")).replace("T", " ")[:19]
                            st.markdown(f"**{when} UTC · {str(h.get('status','')).upper()}** — "
                                     f"Your answer: {md(h.get('your_answer') or '(none)')} · "
                                     f"Buzz: {h.get('buzz_percent', '—')}% · "
                                     f"Time: {h.get('response_seconds', '—')}s")
        else:
            st.info("No missed questions yet. Your old aggregate progress is included when question IDs still match.")

    with tab_history:
        if history:
            hist_subjects = sorted({canonical_category(h.get("category")) for h in history})
            hc, hs, hq = st.columns([2, 2, 2])
            filtered_cats = hc.multiselect("History subjects", hist_subjects, default=hist_subjects)
            filtered_status = hs.multiselect("Results", ["correct", "incorrect", "timeout", "skipped"],
                                              default=["correct", "incorrect", "timeout", "skipped"])
            history_search = hq.text_input("History search", placeholder="Question or your response")
            shown = [h for h in reversed(history)
                     if canonical_category(h.get("category")) in filtered_cats and h.get("status") in filtered_status and
                     (not history_search or history_search.casefold() in
                      (str(h.get("question", "")) + " " + str(h.get("your_answer", ""))).casefold())]
            st.caption(f"{len(shown)} matching attempts")
            a, b = st.columns(2)
            a.download_button("Export history CSV", history_csv(shown), "science_bowl_history.csv", "text/csv", width="stretch")
            b.download_button("Export history JSON", json.dumps(shown, indent=2, ensure_ascii=False),
                              "science_bowl_history.json", "application/json", width="stretch")
            histlimit = st.select_slider("Recent attempts to display", options=[10, 25, 50, 100, 250], value=25)
            for i, event in enumerate(shown[:histlimit]):
                q = lookup.get(str(event.get("question_id"))) or {
                    **event, "_id": str(event.get("question_id")),
                    "answer": event.get("official_answer", ""),
                    "category": canonical_category(event.get("category")),
                    "source_file": event.get("source_file", "")}
                stamp = str(event.get("timestamp_utc", ""))[:16].replace("T", " ")
                prompt_preview = clean_cell(event.get("question", ""))[:90]
                status_icon = "✅" if event.get("correct") else "❌"
                with st.expander(f"{status_icon} {stamp} · {md(text_field(q,'category'))} · {md(prompt_preview)}…"):
                    question_details(q, row_key=f"history_{i}", history=history)
                    st.markdown("**This attempt**")
                    st.markdown(f"Your answer: **{md(event.get('your_answer') or '(no answer)')}**")
                    st.markdown(f"Result: **{event.get('status', '—')}** · Buzz: **{event.get('buzz_percent', '—')}%** "
                             f"· Response time: **{event.get('response_seconds', '—')}s**")
            if len(shown) >= 2:
                ordered = list(reversed(shown))[-75:]
                recent = []
                for i in range(len(ordered)):
                    seg = ordered[max(0, i-9):i+1]
                    recent.append({"Attempt": i+1, "Last 10 accuracy (%)": round(100*sum(e.get("correct") is True for e in seg)/len(seg),1)})
                st.subheader("Recent accuracy trend")
                st.line_chart(pd.DataFrame(recent).set_index("Attempt"))
        else:
            st.info("Detailed history begins once you finish a question in this version.")
    st.stop()

# -----------------------------------------------------------------------------
# PRACTICE
# -----------------------------------------------------------------------------
usable = [q for q in questions if not is_flagged(q)]
if not st.session_state.queue:
    st.subheader("⚡ Quick start")
    q1, q2, q3 = st.columns(3)
    if q1.button("🚀 Quick 10", type="primary", width="stretch", disabled=not usable):
        random_session(usable, 10)
    tossups = [q for q in usable if kind_of(q) == "TOSSUP"]
    if q2.button("🏆 25 toss-ups", width="stretch", disabled=not tossups):
        random_session(tossups, 25)
    missed_pool = [q for q in usable if int(st.session_state.progress.get(q["_id"], {}).get("incorrect", 0))]
    if q3.button(f"🔁 Fix my misses ({len(missed_pool)})", width="stretch", disabled=not missed_pool):
        random_session(missed_pool, 10)

with st.expander("⚙️ Practice settings", expanded=not bool(st.session_state.queue)):
    filter_cols = st.columns([2, 1, 1])
    cats = sorted({text_field(q,"category") for q in questions})
    years = sorted({text_field(q,"year") for q in questions})
    chosen_categories = persistent_multiselect(filter_cols[0], "Subjects", cats, "practice_categories")
    chosen_types = persistent_multiselect(filter_cols[1], "Type", ["TOSSUP", "BONUS"], "practice_types")
    chosen_years = persistent_multiselect(filter_cols[2], "Year", years, "practice_years")
    pcols = st.columns([2, 2, 1])
    practice_pool = pcols[0].selectbox("Question pool", ["All matching", "Only missed", "Never attempted", "Bookmarked"],
                                       key="practice_pool")
    st.session_state.setdefault("practice_count", 20)
    count = pcols[1].slider("Session length", 1, 100, key="practice_count")
    flagged = pcols[2].checkbox("Include flagged", key="practice_flagged")
    st.slider("Reading rate (words/sec)", 1.0, 9.0, step=0.5, key="speed_widget")
    st.caption("Toss-up: 5 seconds after reading/buzz · Bonus: 20 seconds. "
               "Voice, sounds, text visibility, and progress bar are controlled inside the player.")
    if st.button("▶ Start new randomized session", type="primary"):
        pool = []
        for q in questions:
            if (text_field(q,"category") not in chosen_categories or kind_of(q) not in chosen_types
                or text_field(q,"year") not in chosen_years or (is_flagged(q) and not flagged)):
                continue
            p = st.session_state.progress.get(q["_id"], {})
            if practice_pool == "Only missed" and not int(p.get("incorrect", 0)):
                continue
            if practice_pool == "Never attempted" and int(p.get("seen", 0)):
                continue
            if practice_pool == "Bookmarked" and q["_id"] not in st.session_state.bookmarks:
                continue
            pool.append(q)
        random_session(pool, count)

queue = st.session_state.queue
pos = st.session_state.position
if not queue:
    st.info("Pick a quick start, set up your own session, or choose a question in the Question bank.")
    st.stop()

results = [h for h in st.session_state.history if h.get("session_id") == st.session_state.session_id]
right = sum(h.get("correct") is True for h in results)
points = sum(POINTS.get(h.get("type"), 0) for h in results if h.get("correct") is True)
streak = 0
for h in reversed(results):
    if h.get("correct") is not True:
        break
    streak += 1

if pos >= len(queue):
    total = len(results)
    st.subheader("🏁 Session complete")
    if total and right == total == len(queue):
        st.balloons()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Correct", f"{right} / {total}")
    c2.metric("Accuracy", f"{right/total:.0%}" if total else "—")
    c3.metric("Points", points)
    buzzes = [float(h.get("buzz_percent", 0)) for h in results if h.get("status") != "skipped"]
    c4.metric("Average buzz point", f"{sum(buzzes)/len(buzzes):.0f}%" if buzzes else "—")
    if results:
        st.dataframe(pd.DataFrame([{
            "Result": "✅" if h.get("correct") else "❌", "Subject": h.get("category"),
            "Question": h.get("question"), "Your answer": h.get("your_answer") or "—",
            "Official answer": h.get("official_answer")} for h in results]),
            width="stretch", hide_index=True)
    missed_now = {h.get("question_id") for h in results if not h.get("correct")}
    retry = [q for q in queue if q["_id"] in missed_now]
    a, b = st.columns(2)
    if a.button(f"🔁 Retry the {len(retry)} I missed", type="primary", disabled=not retry, width="stretch"):
        random_session(retry, len(retry))
    if b.button("🏠 Back to start", width="stretch"):
        st.session_state.queue, st.session_state.position = [], 0
        st.rerun()
    st.stop()

q = queue[pos]
instance_id = f"{st.session_state.session_id}:{pos}"
saved = st.session_state.last_result
saved_here = saved if isinstance(saved, dict) and saved.get("position") == pos else None

tiles = [("Question", f"{pos+1} / {len(queue)}"), ("Correct", f"{right} / {len(results)}"),
         ("Points", points), ("Streak", f"🔥 {streak}" if streak >= 3 else streak)]
st.markdown('<div class="score">' + "".join(f"<div><span>{n}</span><b>{v}</b></div>" for n, v in tiles)
            + "</div>", unsafe_allow_html=True)
st.progress((pos + bool(saved_here)) / len(queue))

# A fixed key keeps the player (and keyboard focus) in place between questions.
event = reader(question_id=q["_id"], instance_id=instance_id,
               question=q.get("question", ""), answer=q.get("answer", ""),
               subject=text_field(q,"category").upper(), kind=kind_of(q), format=format_of(q),
               options=options_of(q), words_per_second=float(st.session_state.speed_widget),
               saved=saved_here, is_last=pos == len(queue) - 1, key="science_bowl_player", default=None)
if isinstance(event, dict) and event.get("instance_id") == instance_id:
    if event.get("event") == "graded" and record_attempt(event, q, pos, instance_id):
        st.rerun()
    if event.get("event") == "next" and saved_here:
        move_next()

b1, b2 = st.columns(2)
if b1.button("★ Bookmarked" if q["_id"] in st.session_state.bookmarks else "☆ Bookmark this question",
             width="stretch"):
    mark_bookmark(q)
    st.rerun()
if b2.button("⏹ End session and see results", width="stretch"):
    st.session_state.position = len(queue)
    st.rerun()

with st.expander("Source & question details"):
    st.caption(md(f"File: {text_field(q, 'source_file')} · Page: {text_field(q, 'source_page')} · "
                  f"Round: {text_field(q, 'round')} · Number: {text_field(q, 'number')}"))
    if saved_here:
        question_details(q, row_key=f"source_{instance_id}", show_actions=False)
    elif is_flagged(q):
        st.warning(text_field(q, "review_reasons", "Verify against source PDF"))
