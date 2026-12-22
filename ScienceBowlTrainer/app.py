"""Science Bowl Trainer — single-file Streamlit app with accounts.

Install: py -m pip install --upgrade "streamlit>=1.50" pandas requests beautifulsoup4 pymupdf
Run:     py -m streamlit run app.py
Forgot the coach password (on your own computer): py app.py reset-password USERNAME

SAVING DATA PERMANENTLY WHEN HOSTED (Streamlit Community Cloud erases local files on restart):
  1. Create a free Postgres database (for example at neon.com) and copy its connection string.
  2. In your app's Settings -> Secrets add:
         DATABASE_URL = "postgresql://user:password@host/dbname?sslmode=require"
         COACH_CODE = "a private phrase"      (needed to create or restore a coach account)
  3. requirements.txt must list: streamlit>=1.50, pandas, requests, beautifulsoup4, pymupdf,
     altair, sqlalchemy, psycopg2-binary. Then reboot the app.
Without DATABASE_URL the app saves to the local file science_bowl.db, which is fine on your own computer.

Questions: output/questions.csv (your PDFs), output/doe_hs_questions.csv (DOE importer)
Accounts and practice data: science_bowl.db (back this file up)
"""
import csv
import getpass
import hashlib
import hmac
import html as html_lib
import io
import json
import os
import random
import re
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus, unquote, urljoin, urlsplit

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from streamlit.runtime import exists as runtime_exists

BASE = Path(__file__).resolve().parent

FRONTEND_HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{font-family:"Space Grotesk",system-ui,-apple-system,"Segoe UI",sans-serif;
 --page:#0b0f1e;--card:#141a30;--soft:#1c2340;--ink:#f1f3fc;--muted:#99a3c7;--line:#2a3358;
 --accent:#7c6cff;--accent-soft:#282457;--ok:#3ddc97;--ok-soft:#10392e;--bad:#ff7085;--bad-soft:#431a2a;--gold:#ffc857}
:root[data-theme="light"]{--page:#ffffff;--card:#ffffff;--soft:#f3f4fb;--ink:#141a30;--muted:#5d6788;--line:#dfe3f1;
 --accent:#5b49e0;--accent-soft:#ece9ff;--ok:#067a55;--ok-soft:#e3f7ee;--bad:#c01f3d;--bad-soft:#fde8ec;--gold:#a86b00}
*{box-sizing:border-box}body{margin:0;padding:4px 4px 8px;background:var(--page);color:var(--ink)}
.player{position:relative;overflow:hidden;border:1px solid var(--line);border-radius:22px;background:var(--card);padding:18px 20px}
.player::before{content:"";position:absolute;inset:0 0 auto 0;height:4px;background:var(--subject,var(--accent))}
.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.between{justify-content:space-between}
.chip{font-size:12px;font-weight:700;padding:5px 11px;border-radius:30px;background:var(--soft);border:1px solid var(--line)}
.chip.subject{background:var(--subject,var(--accent));border-color:transparent;color:#fff;text-shadow:0 1px 2px rgba(0,0,0,.35)}
.pill{padding:6px 13px;border-radius:30px;font-size:12px;font-weight:800;letter-spacing:.09em;border:1px solid var(--line);color:var(--muted)}
.player[data-phase="reading"] .pill,.player[data-phase="intro"] .pill{color:var(--accent);border-color:var(--accent)}
.player[data-phase="answer"] .pill{background:var(--bad);border-color:var(--bad);color:#14060a}
.tournament{margin:10px 0 0;font-size:14px;font-weight:700;color:var(--subject,var(--accent));overflow-wrap:anywhere}.tournament+.source{margin-top:2px}
.source{margin:10px 0 8px;font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.display{min-height:128px;border-radius:16px;background:var(--soft);padding:20px 22px;font-size:21px;line-height:1.6;font-weight:500;white-space:pre-wrap;overflow-wrap:anywhere}
.display em{font-style:normal;color:var(--muted);font-size:16px}
.unread{color:var(--muted);opacity:.75}.mark{font-size:15px;margin:0 3px}
.reveal{display:block;margin-top:10px;font-size:13px;padding:7px 12px}
.intro{text-align:center;white-space:normal;padding-top:8px}.intro strong{display:block;font-size:32px;color:var(--subject,var(--accent))}
.intro span{font-size:14px;color:var(--muted);letter-spacing:.16em;text-transform:uppercase}
.bar{height:6px;margin:10px 0 5px;background:var(--line);border-radius:20px;overflow:hidden}.fill{height:100%;background:var(--accent);width:0;transition:width .12s linear}
.details{font-size:11px;color:var(--muted)}
button,.linkbtn{border-radius:12px;border:1px solid var(--line);background:var(--soft);color:var(--ink);padding:11px 16px;font:inherit;font-weight:700;cursor:pointer;text-decoration:none;transition:transform .08s,border-color .15s}
button:hover:not(:disabled),.linkbtn:hover{border-color:var(--accent)}button:active:not(:disabled){transform:scale(.97)}
button:disabled{opacity:.4;cursor:not-allowed}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.deck{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:14px;margin:10px 0 2px}
.deck .side{display:flex;flex-direction:column;gap:8px}.deck .side button{width:100%;max-width:200px}
.deck .side:first-child{align-items:flex-end}.deck .side:last-child{align-items:flex-start}
.buzz{width:132px;height:132px;border-radius:50%;border:0;padding:0;margin:8px 12px 18px;color:#fff;font-size:23px;font-weight:900;letter-spacing:.06em;
 background:radial-gradient(circle at 36% 28%,#ff98a6,#f02d55 46%,#b60f37);
 box-shadow:0 9px 0 #790a26,0 14px 30px rgba(240,45,85,.45),0 0 0 9px var(--soft),0 0 0 10px var(--line)}
.buzz:active:not(:disabled){transform:translateY(7px);box-shadow:0 2px 0 #790a26,0 4px 12px rgba(240,45,85,.4),0 0 0 9px var(--soft),0 0 0 10px var(--line)}
.buzz:disabled{opacity:1;filter:grayscale(.75) brightness(.7)}
.buzz:not(:disabled){animation:glow 1.3s ease-in-out infinite alternate}
@keyframes glow{to{filter:brightness(1.18)}}
.panel{padding:16px;border:1px solid var(--line);border-radius:16px;margin-top:12px;animation:rise .18s ease-out}
@keyframes rise{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.ring{--p:100;--c:var(--accent);flex:0 0 78px;height:78px;border-radius:50%;display:grid;place-items:center;
 background:radial-gradient(closest-side,var(--card) 80%,transparent 81%),conic-gradient(var(--c) calc(var(--p)*1%),var(--line) 0)}
.ring.danger{--c:var(--bad)}.ring b{font-size:22px;font-variant-numeric:tabular-nums}
.muted{font-size:13px;color:var(--muted)}
input[type=text]{width:100%;font:inherit;border:2px solid var(--line);background:var(--soft);color:var(--ink);border-radius:12px;padding:12px;margin:4px 0 10px}
input[type=text]:focus{border-color:var(--accent);outline:0}
.choice-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;margin:12px 0}
.choice{position:relative;display:flex;align-items:center;gap:10px;border:2px solid var(--line);padding:10px;border-radius:12px;cursor:pointer;overflow-wrap:anywhere}
.choice:hover{border-color:var(--accent)}.choice:has(input:checked){border-color:var(--accent);background:var(--accent-soft)}
.choice input{position:absolute;opacity:0}.choice:has(input:focus-visible){outline:3px solid var(--accent)}
.letter{display:grid;place-items:center;flex:0 0 30px;height:30px;border-radius:8px;background:var(--soft);font-weight:800}
.choice:has(input:checked) .letter{background:var(--accent);color:#fff}
.result{background:var(--accent-soft);border-left:4px solid var(--accent);border-radius:8px;padding:13px;margin:8px 0;font-weight:700;overflow-wrap:anywhere}
.grade{flex:1}.right{color:var(--ok)}.wrong{color:var(--bad)}.grade.suggested{box-shadow:0 0 0 3px var(--accent)}
.message{padding:13px;border-radius:12px;margin-top:12px;background:var(--accent-soft);font-weight:700;text-align:center;animation:rise .2s}
.message.ok{background:var(--ok-soft);color:var(--ok)}.message.bad{background:var(--bad-soft);color:var(--bad)}
.next{display:block;width:100%;margin-top:10px;font-size:17px;padding:14px}
.tools{margin-top:10px;justify-content:center}.tools .linkbtn,.tools button{font-size:12px;padding:8px 12px}
.foot{margin-top:10px;padding-top:10px;border-top:1px solid var(--line);justify-content:center;gap:14px;font-size:12px;color:var(--muted)}
.foot label{display:flex;align-items:center;gap:5px;cursor:pointer}.foot input{accent-color:var(--accent);margin:0}
select{font:inherit;font-size:12px;max-width:190px;padding:4px;border-radius:8px;border:1px solid var(--line);background:var(--soft);color:var(--ink)}
.hint{margin:8px 0 0;font-size:11px;color:var(--muted);text-align:center}
kbd{border:1px solid var(--line);border-bottom-width:3px;border-radius:5px;padding:0 5px;background:var(--soft);font-family:inherit;font-weight:700}
.confetti{position:absolute;top:-12px;width:8px;height:12px;pointer-events:none;animation:fall 1.3s ease-in forwards}
@keyframes fall{to{transform:translateY(560px) rotate(600deg);opacity:0}}
[hidden]{display:none!important}
@media(max-width:560px){.player{padding:14px}.display{font-size:18px;min-height:110px;padding:15px}.choice-list{grid-template-columns:1fr}
 .deck{grid-template-columns:1fr 1fr}.deck .buzzcell{grid-column:1/-1;grid-row:1;justify-self:center}.deck .side:first-child,.deck .side:last-child{align-items:stretch}.hint{display:none}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.confetti{display:none}}
</style></head><body>
<div class="player" id="player" data-phase="ready">
 <div class="row between">
  <span class="row"><span id="tagSubject" class="chip subject"></span><span id="tagKind" class="chip"></span><span id="tagFormat" class="chip"></span></span>
  <span id="state" class="pill" aria-live="polite">READY</span>
 </div>
 <div class="tournament" id="tournament" hidden></div>
 <div class="source" id="source"></div>
 <div class="display" id="display"></div>
 <div id="progressArea"><div class="bar"><div class="fill" id="fill"></div></div><div class="row between details"><span id="words"></span><span id="readTime"></span></div></div>
 <div id="readerButtons" class="deck">
  <div class="side"><button id="start" class="primary">▶ Start</button></div>
  <div class="buzzcell"><button id="buzz" class="buzz" disabled>BUZZ</button></div>
  <div class="side"><button id="restart">↺ Restart</button><button id="skip">⏭ Skip</button></div>
 </div>
 <div id="answerPanel" class="panel" hidden>
  <div class="row between"><div><b id="answerLabel">Answer now</b><div class="muted" id="answerSubtitle"></div></div><div class="ring" id="ring"><b id="timer">5.0</b></div></div>
  <div id="choices" class="choice-list" hidden></div>
  <input type="text" id="typed" autocomplete="off" spellcheck="false" aria-label="Your answer">
  <button class="primary" id="lock">Lock in answer ↵</button>
 </div>
 <div class="panel" id="reviewPanel" hidden>
  <strong>Official answer</strong><div class="result" id="official"></div>
  <div class="muted" id="yourResponse"></div>
  <div id="gradeButtons" class="row" style="margin-top:10px"><button id="right" class="grade right">✅ I was correct (C)</button><button id="wrong" class="grade wrong">❌ I was wrong (I)</button></div>
 </div>
 <div class="message" id="message" role="status" hidden></div>
 <button class="next primary" id="next" hidden>Next question →</button>
 <div class="row tools" id="researchTools" hidden><button id="copyQuestion" type="button">📋 Copy question</button><a class="linkbtn" id="googleQuestion" href="https://www.google.com/" target="_blank" rel="noopener noreferrer">🔍 Search on Google ↗</a><span class="muted" id="copiedNote" aria-live="polite"></span></div>
 <div class="row foot">
  <label><input id="voice" type="checkbox"> 🔊 Voice</label>
  <select id="voiceList" aria-label="Narrator voice" hidden></select>
  <label><input id="sounds" type="checkbox" checked> 🎵 Sounds</label>
  <label><input id="showText" type="checkbox" checked> Show text</label>
  <label><input id="showBar" type="checkbox" checked> Progress bar</label>
 </div>
 <p class="hint" id="hint"></p>
</div>
<script>
(() => {
 'use strict';
 const $=id=>document.getElementById(id);
 const send=(type,data={})=>window.parent.postMessage({isStreamlitMessage:true,type,...data},'*');
 const notify=value=>send('streamlit:setComponentValue',{value,dataType:'json'});
 let lastHeight=0;
 const resize=()=>{const h=Math.ceil($('player').offsetHeight+14);if(h!==lastHeight){lastHeight=h;send('streamlit:setFrameHeight',{height:h});}};
 const synth=window.speechSynthesis;
 const pref=(name,fallback)=>{try{let v=localStorage.getItem('sb_'+name);return v===null?fallback:v==='true';}catch(_){return fallback;}};
 const store=(name,val)=>{try{localStorage.setItem('sb_'+name,String(val));}catch(_){}};
 for(const [id,fallback] of [['voice',false],['sounds',true],['showText',true],['showBar',true]])$(id).checked=pref(id,fallback);
 if(!synth){$('voice').checked=false;$('voice').disabled=true;$('voice').title='Speech synthesis is unavailable in this browser';}
 let preferredVoice='';try{preferredVoice=localStorage.getItem('sb_voiceName')||'';}catch(_){}
 const COLORS={'biology':'#199a52','chemistry':'#9b3fe0','physics':'#2f6fed','mathematics':'#e8620c','math':'#e8620c','earth and space':'#0a8fb0','energy':'#b98300','general science':'#d63a82'};
 let args=null,instance=null,wordList=[],wordStarts=[],spokenQuestion='',phase='ready';
 let introToken=0,shown=0,playing=false,tickAt=0,accumMs=0;
 let voiceActive=false,utterances=[],voiceToken=0,voiceStart=0,voiceBase=0,voiceMaxMs=0,boundaries=false;
 let answerStart=0,deadline=0,answerLimit=5,answerOrigin='',buzzPct=0,answerTime=0,submitted='',pickedLetter='',typedText='',sent=false,saved=false,revealed=false;
 let lastShown=-1,lastSecond=0,audio=null;
 const now=()=>performance.now();
 const cap=(value,min,max)=>Math.max(min,Math.min(max,value));
 const options=()=>Array.isArray(args?.options)?args.options:[];
 const rate=()=>cap(Number(args?.words_per_second||3),0.5,15);
 const percentRead=()=>wordList.length?Math.round(shown/wordList.length*1000)/10:0;
 const heardChars=()=>shown>0?wordStarts[shown-1]+wordList[shown-1].length:0;
 const interrupted=()=>answerOrigin==='buzzed'&&shown<wordList.length;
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
 function populateVoices(){if(!synth)return;const list=$('voiceList'),vs=synth.getVoices();list.replaceChildren();list.appendChild(new Option('Default voice',''));
  for(const v of vs)list.appendChild(new Option(`${v.name} (${v.lang})`,v.name));
  list.value=vs.some(v=>v.name===preferredVoice)?preferredVoice:'';list.hidden=!$('voice').checked||!vs.length;resize();}
 if(synth){synth.addEventListener?.('voiceschanged',populateVoices);populateVoices();}
 function pickVoice(){
  const vs=synth.getVoices();
  // Voices installed on the computer start much faster than online ones.
  return vs.find(v=>v.name===$('voiceList').value)||vs.find(v=>v.localService&&/^en[-_]US/i.test(v.lang))||vs.find(v=>v.localService&&/^en/i.test(v.lang));
 }
 function makeUtterance(text){const u=new SpeechSynthesisUtterance(text);u.lang='en-US';u.rate=cap(rate()/3,0.6,2.1);const v=pickVoice();if(v)u.voice=v;return u;}

 function haltVoice(){voiceToken++;voiceActive=false;utterances=[];try{synth?.cancel();}catch(_){}}
 function stopActivity(){introToken++;haltVoice();playing=false;}
 function continueSilently(){
  haltVoice();accumMs=shown*1000/rate();tickAt=now();
  $('message').hidden=false;$('message').className='message';$('message').textContent='Voice playback stopped, so the question is continuing silently.';
  resize();
 }
 // Math problems: say "minus" for dashes. map[] sends each spoken character back to its place in the shown text.
 function speechText(src){
  const mp=/math|physics/i.test(String(args&&args.subject||''));
  const NAMES={A:'aye',B:'bee',C:'see',D:'dee',E:'ee',F:'eff',G:'jee',H:'aitch',I:'eye',J:'jay',K:'kay',L:'ell',M:'em',N:'en',O:'oh',P:'pee',Q:'cue',R:'are',S:'ess',T:'tee',U:'you',V:'vee',W:'double you',X:'ex',Y:'why',Z:'zee'};
  const sepPre=/(?<![A-Za-z0-9])[A-Z](\s*,\s*(and\s+|or\s+)?|\s+(and|or)\s+)$/,sepPost=/^(\s*,\s*(and\s+|or\s+)?|\s+(and|or)\s+)[A-Z](?![A-Za-z0-9'])/;
  const cue=/\b(point|points|vertex|vertices|angle|triangle|variable|variables|letter|letters|side|sides|segment|line|label|labeled|labelled|vitamin|type|option|choice|answer|let|set|matrix|vector|constant|constants|integers|numbers)\s+$/i;
  let out='',map=[];
  for(let i=0;i<src.length;i++){
   const c=src[i];
   const emit=t=>{for(const ch of t){out+=ch;map.push(i);}};
   // A lone capital letter that is meant as a letter (A, B, C, D / point A / A) ...) is spelled out
   if(/[A-Z]/.test(c)&&!/[A-Za-z0-9]/.test(src[i-1]||'')&&!/[A-Za-z0-9']/.test(src[i+1]||'')){
    const before=src.slice(Math.max(0,i-30),i),after=src.slice(i+1,i+30),n=src[i+1]||'';
    if(sepPre.test(before)||sepPost.test(after)||n===')'||n==='.'&&c!=='I'||cue.test(before)){emit(NAMES[c]);continue;}
   }
   if(!mp){out+=c;map.push(i);continue;}
   // Comparison operators
   if(c==='>'||c==='<'||c==='\u2265'||c==='\u2264'){
    const n=src[i+1]||'',p=src[i-1]||'';
    const eq=(c==='>'||c==='<')&&n==='=';
    const arrow=(c==='>'&&(p==='-'||p==='='))||(c==='<'&&(n==='-'||n==='='&&false));
    if(!arrow){
     const base=(c==='>'||c==='\u2265')?'greater than':'less than';
     const orEq=eq||c==='\u2265'||c==='\u2264';
     emit(' is '+base+(orEq?' or equal to ':' '));
     if(eq)i++;
     continue;
    }
   }
   // A single letter followed straight away by digits (x3, 3x3) is an exponent
   if(/\d/.test(c)&&/[A-Za-z]/.test(src[i-1]||'')&&!/[A-Za-z]/.test(src[i-2]||'')){
    emit(' to the power of ');
    out+=c;map.push(i);continue;
   }
   if(c==='^'&&/[\w)]/.test(src[i-1]||'')){emit(' to the power of ');continue;}
   if('-\u2212\u2013\u2014'.includes(c)){
    const a=src[i-1]||'',b=src[i+1]||'';
    const spaced=/\s/.test(a)&&/\s/.test(b);
    const wordA=/[A-Za-z]{2,}$/.test(src.slice(Math.max(0,i-3),i)),wordB=/^[A-Za-z]{2,}/.test(src.slice(i+1,i+4));
    const hyphenInWord=wordB&&!spaced&&(wordA||/[A-Za-z]/.test(a));
    const mathy=/[\d)\]}.]/.test(a)||/[A-Za-z]/.test(a)&&!wordA||/[\s(\[{=+*\/^<>,:;]/.test(a)||!a;
    const next=/[\w(\[{.\u221a\u03c0]/.test(b)||/\s/.test(b);
    const dash=c==='\u2014'&&!spaced;
    if(!hyphenInWord&&!dash&&mathy&&next){
     const word=(/\S/.test(a)&&a!=='('&&a!=='['&&a!=='{'&&a!=='='&&a!=='+'?' ':'')+'minus ';
     for(const ch of word){out+=ch;map.push(i);}
     continue;
    }
   }
   out+=c;map.push(i);
  }
  map.push(src.length);
  return{text:out,map};
 }
 function questionUtterance(token){
  const offset=wordStarts[shown]||0;voiceBase=shown;boundaries=false;
  const words=wordList.length-shown,speed=cap(rate()/3,0.6,2.1);voiceMaxMs=words/(1.5*speed)*1000+10000;
  const sp=speechText(spokenQuestion.slice(offset));
  const u=makeUtterance(sp.text);
  u.onboundary=e=>{if(token!==voiceToken||phase!=='reading')return;boundaries=true;const at=offset+(sp.map[Math.min(e.charIndex||0,sp.map.length-1)]||0);let i=0;while(i<wordStarts.length&&wordStarts[i]<=at)i++;shown=Math.max(shown,i);render();};
  u.onend=()=>{if(token!==voiceToken||phase!=='reading')return;voiceActive=false;shown=wordList.length;beginAnswer('finished');};
  u.onerror=()=>{if(token!==voiceToken)return;if(phase==='intro')startReading(false);if(phase==='reading')continueSilently();};
  return u;
 }
 // Reads from the current word, so pause and resume behave the same in every browser.
 function speakFromHere(){
  if(!synth||!$('voice').checked)return false;
  try{haltVoice();const u=questionUtterance(voiceToken);utterances=[u];voiceActive=true;voiceStart=now();synth.speak(u);return true;}
  catch(_){voiceActive=false;return false;}
 }
 // The announcement and the question are queued together so there is no dead air between them.
 function speakIntroAndQuestion(token){
  try{
   haltVoice();const voice=voiceToken;
   const subject=String(args.subject).toLowerCase().replace(/\b\w/,c=>c.toUpperCase());
   // No punctuation: full stops and commas are what caused the long pauses.
   const intro=makeUtterance(`${subject} ${args.kind==='BONUS'?'bonus':'toss up'} ${String(args.format).toLowerCase()}`);
   const body=questionUtterance(voice);
   const begin=()=>{if(voice===voiceToken&&token===introToken&&phase==='intro')startReading(true);};
   intro.onend=begin;
   intro.onerror=()=>{if(voice===voiceToken&&phase==='intro')startReading(false);};
   body.onstart=()=>{if(voice!==voiceToken)return;begin();voiceStart=now();};
   utterances=[intro,body];voiceActive=true;voiceStart=now();synth.speak(intro);synth.speak(body);
   setTimeout(()=>{if(token===introToken&&phase==='intro')startReading(false);},9000);
   return true;
  }catch(_){voiceActive=false;return false;}
 }
 function startReading(voiceRunning){
  if(!voiceRunning)haltVoice();
  phase='reading';tickAt=now();accumMs=0;if(voiceRunning)voiceStart=now();render();
 }
 function beginIntro(){
  const token=++introToken;phase='intro';playing=true;render();
  if(synth&&$('voice').checked&&speakIntroAndQuestion(token))return;
  setTimeout(()=>{if(token===introToken&&phase==='intro'&&playing){phase='reading';tickAt=now();accumMs=0;render();}},700);
 }
 function start(){
  if(phase==='ready'||phase==='paused_intro'){shown=0;beginIntro();}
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
  // Buzzing always gives 5 seconds. A bonus that is read to the end keeps its 20.
  answerLimit=origin==='finished'&&args.kind==='BONUS'?20:5;
  answerStart=now();deadline=answerStart+answerLimit*1000;lastSecond=answerLimit;makeChoices();render();
  setTimeout(()=>{if(phase!=='answer')return;window.focus();
   const target=$('typed').hidden?$('choices').querySelector('input'):$('typed');target?.focus({preventScroll:true});},60);
 }
 // Only choices that were actually read are offered.
 function heardOptions(){
  const lower=spokenQuestion.toLowerCase(),limit=heardChars();
  return options().filter(o=>{if(shown>=wordList.length)return true;const text=String(o.text).toLowerCase(),at=lower.lastIndexOf(text);return at>=0&&at+text.length<=limit;});
 }
 function makeChoices(){
  const box=$('choices');box.replaceChildren();const opts=heardOptions();box.hidden=!opts.length;
  for(const o of opts){const label=document.createElement('label');label.className='choice';
   const radio=document.createElement('input');radio.type='radio';radio.name='option';radio.value=o.letter;
   const letter=document.createElement('span');letter.className='letter';letter.textContent=o.letter;
   const text=document.createElement('span');text.textContent=o.text;label.append(radio,letter,text);box.appendChild(label);}
  // Typing is offered for short answers, and for multiple choice after an early buzz.
  const typing=!options().length||interrupted();$('typed').hidden=!typing;
  $('typed').placeholder=options().length?'Type W, X, Y, Z or the answer, then press Enter':'Type your answer and press Enter';
 }
 function readSelection(){
  typedText=$('typed').hidden?'':$('typed').value.trim();const c=$('choices').querySelector('input:checked');
  pickedLetter=typedText||!c?'':c.value;
  if(typedText)return typedText;
  return pickedLetter?`${pickedLetter}) ${options().find(o=>o.letter===pickedLetter)?.text||''}`:'';
 }
 // Returns true or false when the response can be checked reliably, otherwise null.
 function suggestion(){
  if(!submitted)return null;const official=String(args.answer||'');
  const norm=s=>String(s).toLowerCase().replace(/[^\p{L}\p{N}.\-−\/^+]+/gu,' ').trim().replace(/\.+$/,'');
  const plain=norm(official.replace(/\s+\([^)]*\)/g,''));
  const same=s=>norm(s)===norm(official)||norm(s)===plain;
  if(options().length){
   const m=official.match(/^\s*([WXYZ])(?:\s*[).:]|\s*$|\s+[-–—]\s)/i);
   const key=m?m[1].toUpperCase():options().find(o=>same(o.text))?.letter;
   if(pickedLetter)return key?pickedLetter===key:null;
   if(/^[wxyz]$/i.test(typedText))return key?typedText.toUpperCase()===key:null;
   const answer=options().find(o=>o.letter===key);return answer&&norm(answer.text)===norm(typedText)?true:null;
  }
  return same(submitted)?true:null;
 }
 function lock(){
  if(phase!=='answer')return;if(now()>=deadline){timeout();return;}
  submitted=readSelection();answerTime=(now()-answerStart)/1000;phase='review';document.activeElement?.blur();
  const verdict=suggestion();
  if(args.auto_grade&&verdict!==null){finish(verdict,verdict?'correct':'incorrect',true);return;}
  render();
 }
 function timeout(){if(phase!=='answer')return;submitted=readSelection();answerTime=answerLimit;finish(false,'timeout');}
 function skip(){if(!['ready','intro','paused_intro','reading','paused'].includes(phase))return;stopActivity();submitted='';answerTime=0;buzzPct=percentRead();finish(false,'skipped');}
 function finish(correct,status,fromLock=false){
  if(sent||!args||phase==='graded')return;stopActivity();sent=true;phase='graded';document.activeElement?.blur();render();
  if(correct){beep(660,.15);beep(880,.25,.13);confetti();}else if(status!=='skipped'){beep(200,.3,0,'triangle');}
  notify({event:'graded',event_id:newId(),question_id:args.question_id,instance_id:args.instance_id,
   status,correct:correct===true,your_answer:submitted,response_seconds:answerTime,buzz_percent:buzzPct,
   words_heard:shown,words_total:wordList.length,interrupted:interrupted()});
 }
 function goNext(){if(!saved||!args||$('next').disabled)return;$('next').disabled=true;notify({event:'next',event_id:newId(),instance_id:args.instance_id,question_id:args.question_id});}

 function reset(){
  stopActivity();phase='ready';shown=0;tickAt=0;accumMs=0;sent=false;saved=false;revealed=false;answerStart=0;deadline=0;answerTime=0;answerOrigin='';buzzPct=0;submitted='';lastShown=-1;
  $('typed').value='';$('choices').replaceChildren();$('message').hidden=true;$('next').disabled=false;render();
 }
 function configure(data){
  if(!data?.instance_id)return;const isNew=instance!==data.instance_id;args=data;
  if(isNew){instance=data.instance_id;spokenQuestion=String(data.question||'').trim();const opts=options();
   // Avoid duplicating choices already printed inside the question.
   if(opts.length&&!opts.every(o=>spokenQuestion.toLowerCase().includes(String(o.text||'').toLowerCase())))spokenQuestion+='\n\n'+opts.map(o=>`${o.letter}) ${o.text}`).join('\n');
   wordList=[];wordStarts=[];for(const m of spokenQuestion.matchAll(/\S+/g)){wordList.push(m[0]);wordStarts.push(m.index);}
   $('player').style.setProperty('--subject',COLORS[String(data.subject).toLowerCase()]||'#6a5cf0');
   reset();if(document.hasFocus())$('start').focus({preventScroll:true});}
  if(data.saved){
   if(!saved){stopActivity();saved=true;if(!sent){sent=true;shown=cap(Number(data.saved.words_heard)||0,0,wordList.length);submitted=String(data.saved.your_answer||'');}phase='graded';}
   const status=String(data.saved.status||'incorrect'),ok=!!data.saved.correct;
   $('message').hidden=false;$('message').className=ok?'message ok':'message bad';
   $('message').textContent=ok?`🎉 Correct! +${args.kind==='BONUS'?10:4} points`:({timeout:'⏱ Time ran out. Saved to your review list.',skipped:'⏭ Skipped. Saved to your review list.'}[status]||'Not this time. Saved to your review list.');
  }
  render();
 }

 function renderText(){
  const box=$('display'),done=phase==='review'||phase==='graded';box.replaceChildren();
  const add=(tag,text,cls)=>{const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;box.appendChild(el);return el;};
  if(phase==='intro'||phase==='paused_intro'){const x=add('div','','intro'),a=document.createElement('strong'),b=document.createElement('span');
   a.textContent=args.subject;b.textContent=`${args.kind==='BONUS'?'Bonus':'Toss-up'} · ${args.format}`;x.append(a,b);return;}
  if(phase==='ready'){add('em','Press Start or the space bar. Press space again to buzz.');return;}
  const heard=spokenQuestion.slice(0,heardChars()),rest=spokenQuestion.slice(heardChars()),all=shown>=wordList.length;
  if(!done){
   if(!$('showText').checked){add('em','Question text is hidden. Listen and buzz.');return;}
   if(shown>0)add('span',heard+(phase==='answer'&&!all?' …':''));else add('em',phase==='answer'?'You buzzed before the first word.':'Listen…');return;
  }
  add('span',heard);
  if(all)return;
  if(revealed){if(answerOrigin==='buzzed'||Number(args.saved?.words_heard)<wordList.length)add('span',' 🔔','mark');add('span',rest,'unread');return;}
  add('span',' … ','unread');
  const b=add('button','👁 Show the unread part','reveal');b.type='button';b.addEventListener('click',()=>{revealed=true;render();});
 }
 function render(){
  if(!args)return;
  $('player').dataset.phase=phase;
  $('state').textContent={ready:'READY',intro:'ANNOUNCING',paused_intro:'PAUSED',reading:'READING',paused:'PAUSED',answer:'ANSWER NOW',review:'CHECK ANSWER',graded:'SAVED'}[phase];
  $('tagSubject').textContent=args.subject;$('tagKind').textContent=`${args.kind==='BONUS'?'Bonus':'Toss-up'} · ${args.kind==='BONUS'?10:4} pts`;$('tagFormat').textContent=args.format;
  $('tournament').hidden=!args.tournament;$('tournament').textContent=args.tournament?`🏆 ${args.tournament}`:'';$('source').textContent=args.source?`📄 ${args.source}`:'';
  const done=phase==='review'||phase==='graded';
  renderText();
  $('progressArea').hidden=!$('showBar').checked;
  $('fill').style.width=`${wordList.length?100*shown/wordList.length:0}%`;
  $('words').textContent=`${shown} / ${wordList.length} words`;
  $('readTime').textContent=shown>=wordList.length?'Question read':`${Math.round(percentRead())}% read`;
  $('readerButtons').hidden=!['ready','intro','paused_intro','reading','paused'].includes(phase);
  $('start').textContent=phase==='reading'||phase==='intro'?'⏸ Pause':phase==='ready'?'▶ Start':'▶ Resume';
  $('restart').disabled=phase==='ready';$('buzz').disabled=!['reading','paused'].includes(phase);
  $('voice').disabled=phase!=='ready'||!synth;$('voiceList').disabled=phase!=='ready';
  $('answerPanel').hidden=phase!=='answer';$('answerLabel').textContent=`${answerLimit} seconds to answer`;
  $('answerSubtitle').textContent=answerOrigin==='finished'?'The question is finished.':interrupted()?`You interrupted at ${Math.round(buzzPct)}%.`+(options().length?' Unread choices stay hidden.':''):'You buzzed.';
  $('reviewPanel').hidden=!done;$('official').textContent=done?String(args.answer||''):'';
  $('yourResponse').textContent=submitted?`Your answer: ${submitted}`:'No answer submitted.';
  const hint=phase==='review'?suggestion():null;
  $('right').classList.toggle('suggested',hint===true);$('wrong').classList.toggle('suggested',hint===false);
  $('gradeButtons').hidden=phase!=='review';
  $('next').hidden=!saved;$('next').textContent=args.is_last?'See my results 🏁':'Next question → (N)';
  // Search tools appear only after the answer is locked, never while the timer runs.
  $('researchTools').hidden=!done;
  $('googleQuestion').href='https://www.google.com/search?q='+encodeURIComponent(spokenQuestion);
  if(phase==='graded'&&!saved){$('message').hidden=false;$('message').className='message';$('message').textContent='Saving…';}
  $('hint').innerHTML=phase==='answer'?(options().length?'<kbd>W</kbd> <kbd>X</kbd> <kbd>Y</kbd> <kbd>Z</kbd> choose · <kbd>Enter</kbd> lock in':'<kbd>Enter</kbd> lock in your answer'):
   phase==='review'?'<kbd>C</kbd> correct · <kbd>I</kbd> incorrect':phase==='graded'?'<kbd>N</kbd> next question':'<kbd>Space</kbd> start, then buzz';
  if(phase==='answer')tickTimer(now());
  resize();
 }
 function tickTimer(t){
  const remain=Math.max(0,(deadline-t)/1000);$('timer').textContent=remain.toFixed(1);
  $('ring').style.setProperty('--p',100*remain/answerLimit);$('ring').classList.toggle('danger',remain<=2);
  const second=Math.ceil(remain);if(second<lastSecond){lastSecond=second;if(second<=3&&second>0)beep(520,.07);}
 }
 function frame(){
  const t=now();
  if(phase==='reading'&&playing){
   if(voiceActive){
    const elapsed=t-voiceStart;
    // Some browsers stop speaking without saying so; do not leave the question stuck.
    if((elapsed>2500&&!synth.speaking&&!synth.pending)||elapsed>voiceMaxMs)continueSilently();
    else if(!boundaries&&elapsed>450){const estimate=voiceBase+Math.floor(elapsed*rate()/1000);shown=Math.max(shown,Math.min(wordList.length-1,estimate));}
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
  catch(_){const t=document.createElement('textarea');t.value=spokenQuestion;document.body.appendChild(t);t.select();const ok=document.execCommand('copy');t.remove();$('copiedNote').textContent=ok?'Copied!':'Copy is not allowed here.';}
  setTimeout(()=>{$('copiedNote').textContent='';},2200);});
 for(const id of ['showText','showBar','sounds'])$(id).addEventListener('change',e=>{store(id,e.target.checked);e.target.blur();render();});
 $('voice').addEventListener('change',e=>{store('voice',e.target.checked);e.target.blur();populateVoices();});
 $('voiceList').addEventListener('change',e=>{preferredVoice=e.target.value;try{localStorage.setItem('sb_voiceName',preferredVoice);}catch(_){}e.target.blur();});
 const isSpace=e=>e.code==='Space'||e.key===' ';
 function onKey(e){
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
 }
 document.addEventListener('keydown',onKey,true);
 // Stops a focused button from also being clicked when Space is released (Firefox).
 document.addEventListener('keyup',e=>{if(isSpace(e)&&document.activeElement?.tagName==='BUTTON')e.preventDefault();},true);
 // Let the space bar buzz even when the student clicked somewhere else on the page.
 let host=null;try{host=window.parent.document;}catch(_){}
 const hostKeys=e=>{if(!window.frameElement?.isConnected)return;
  if(e.target.closest?.('input,textarea,select,button,a,summary,[contenteditable="true"],[role="button"],[role="tab"],[role="option"],[role="slider"],[role="dialog"]'))return;
  onKey(e);};
 host?.addEventListener('keydown',hostKeys,true);
 window.addEventListener('message',e=>{
  if(e.data?.type!=='streamlit:render')return;
  const theme=e.data.theme;
  if(theme?.base)document.documentElement.dataset.theme=theme.base;
  if(theme?.backgroundColor)document.documentElement.style.setProperty('--page',theme.backgroundColor);
  configure(e.data.args||{});
 });
 window.addEventListener('pagehide',()=>{stopActivity();host?.removeEventListener('keydown',hostKeys,true);});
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
# QUESTIONS
# -----------------------------------------------------------------------------
PROGRESS_FILE = BASE / "practice_progress.json"   # files from the earlier, no-login version
HISTORY_FILE = BASE / "practice_history.json"
BOOKMARK_FILE = BASE / "practice_bookmarks.json"
GENERATED_FRONTEND = BASE / ".science_bowl_player"
PRIMARY_FILE = BASE / "output" / "questions.csv"
POINTS = {"TOSSUP": 4, "BONUS": 10}
TYPES = ["TOSSUP", "BONUS"]
FORMATS = ["MULTIPLE CHOICE", "SHORT ANSWER"]
TYPE_LABELS = {"TOSSUP": "Toss-up", "BONUS": "Bonus"}
FORMAT_LABELS = {"MULTIPLE CHOICE": "Multiple choice", "SHORT ANSWER": "Short answer"}
DEFAULT_PREFS = {"subjects": [], "types": [], "formats": [], "years": [], "length": 10,
                 "rate": 3.0, "auto_grade": True, "daily_goal": 20, "include_flagged": False}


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
        return default
    return value if isinstance(value, type(default)) else default


def text_field(q, key, default="Unknown"):
    return clean_cell(q.get(key)) or default


def md(value):
    """Show text literally, so $, * and _ in formulas are not reformatted."""
    return re.sub(r"([\\`*_$\[\]<>#~|])", r"\\\1", str(value or ""))


def kind_of(q):
    return "BONUS" if "bonus" in text_field(q, "type").casefold() else "TOSSUP"


def format_of(q):
    fmt = text_field(q, "format").casefold()
    return "MULTIPLE CHOICE" if "multiple" in fmt or any(clean_cell(q.get("choice_"+c)) for c in "wxyz") else "SHORT ANSWER"


def options_of(q):
    return [{"letter": c.upper(), "text": clean_cell(q.get("choice_"+c))}
            for c in "wxyz" if clean_cell(q.get("choice_"+c))]


def is_flagged(q):
    return str(q.get("needs_review", "")).lower() in ("true", "1", "yes")


def spoken_text(q):
    """The text the player reads; must match the player's own rule."""
    text = str(q.get("question") or "").strip()
    opts = options_of(q)
    if opts and not all(o["text"].lower() in text.lower() for o in opts):
        text += "\n\n" + "\n".join(f"{o['letter']}) {o['text']}" for o in opts)
    return text


def source_label(q):
    """Full path of the source file (and page) shown above the question while practising."""
    path = clean_cell(q.get("source_file")).replace("\\", "/").strip()
    if not path:
        return clean_cell(q.get("source")) or "Unknown source"
    page = clean_cell(q.get("source_page"))
    return f"{path} · page {page}" if page else path


_GENERIC_FOLDER = re.compile(r"^(science.?bowl.*|rounds?|output|uploads?|data|packets?|questions?|\.|\.\.)$", re.I)


def tournament_of(q):
    """Tournament name taken from the folder path, e.g. '2022 MIT Packets'."""
    path = clean_cell(q.get("source_file")).replace("\\", "/")
    folders = [p.strip() for p in path.split("/")[:-1] if p.strip()]
    names = []
    for part in folders:
        part = re.sub(r"-\d{8}T\d{6}Z(-\d+)*$", "", part).strip()   # Google Drive download suffix
        if part and (not names or names[-1].lower() != part.lower()):
            names.append(part)
    for part in names:
        if not _GENERIC_FOLDER.match(part):
            return re.sub(r"\s*\((for release|released?)\)\s*$", "", part, flags=re.I).strip()
    return clean_cell(q.get("source"))


def question_google_url(question):
    return "https://www.google.com/search?q=" + quote_plus(clean_cell(question)[:1500])


def filter_pool(questions, subjects=(), types=(), formats=(), years=(), include_flagged=False):
    """An empty selection means 'everything'."""
    return [q for q in questions
            if (not subjects or text_field(q, "category") in subjects)
            and (not types or kind_of(q) in types)
            and (not formats or format_of(q) in formats)
            and (not years or text_field(q, "year") in years)
            and (include_flagged or not is_flagged(q))]


def build_match(pool, pairs):
    """Toss-up then bonus. Prefers the printed partner of each toss-up."""
    tossups = [q for q in pool if kind_of(q) == "TOSSUP"]
    bonuses = [q for q in pool if kind_of(q) == "BONUS"]
    random.shuffle(tossups)
    random.shuffle(bonuses)

    def printed_key(q):
        file, number = clean_cell(q.get("source_file")), clean_cell(q.get("number"))
        return (file, clean_cell(q.get("round")), number) if file and number else None

    partners = {printed_key(b): b for b in bonuses if printed_key(b)}
    queue, used = [], set()
    for toss in tossups:
        if len(queue) >= pairs * 2:
            break
        bonus = partners.get(printed_key(toss))
        if not bonus or bonus["_id"] in used:
            bonus = next((b for b in bonuses if b["_id"] not in used
                          and b.get("category") == toss.get("category")), None)
        if bonus:
            used.add(bonus["_id"])
            queue += [toss, bonus]
    return queue

# -----------------------------------------------------------------------------
# ACCOUNTS AND SAVED DATA
# Saved in a free cloud Postgres database when DATABASE_URL is set (this survives
# restarts and redeploys on Streamlit Community Cloud). Otherwise it is saved in the
# local file science_bowl.db, which is fine on your own computer but is erased by
# free hosts whenever the app restarts.
# -----------------------------------------------------------------------------
def app_secret(name):
    value = os.environ.get(name)
    if not value:
        try:
            value = st.secrets.get(name)
        except Exception:
            value = None
    return str(value).strip() if value else ""


def database_url():
    url = app_secret("DATABASE_URL")
    if not url:
        try:  # also accepts [database] url = "..." and Streamlit's [connections.neon] url = "..."
            found = st.secrets
            for section in ("database", "db", "postgres", "neon", "supabase"):
                if section in found and found[section].get("url"):
                    url = str(found[section]["url"])
                    break
            if not url and "connections" in found:
                for conn in found["connections"].values():
                    if hasattr(conn, "get") and conn.get("url"):
                        url = str(conn["url"])
                        break
        except Exception:
            pass
    url = (url or "").strip().strip("\"'")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg2://" + url[len(prefix):]
    return url


DB_URL = database_url()
DB_FILE = BASE / "science_bowl.db"


def on_temporary_disk():
    """True on hosts (like Streamlit Community Cloud) that erase local files on restart."""
    return not DB_URL and (str(BASE).startswith("/mount/src") or Path.home().as_posix() == "/home/adminuser")


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id {PK}, username TEXT NOT NULL {NAME}, display_name TEXT NOT NULL, role TEXT NOT NULL,
  salt {BLOB} NOT NULL, password_hash {BLOB} NOT NULL,
  prefs TEXT NOT NULL DEFAULT '{}', failed INTEGER NOT NULL DEFAULT 0,
  locked_until {REAL} NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(
  id {PK}, user_id INTEGER NOT NULL, event_id TEXT NOT NULL,
  session_id TEXT, mode TEXT, question_id TEXT NOT NULL, category TEXT, type TEXT, format TEXT,
  question TEXT, official_answer TEXT, your_answer TEXT, correct INTEGER NOT NULL, status TEXT,
  buzz_percent {REAL}, words_heard INTEGER, words_total INTEGER, response_seconds {REAL},
  interrupted INTEGER NOT NULL DEFAULT 0, source_file TEXT, source_url TEXT, created_at TEXT NOT NULL,
  UNIQUE(user_id, event_id));
CREATE INDEX IF NOT EXISTS attempts_user ON attempts(user_id, created_at);
CREATE TABLE IF NOT EXISTS bookmarks(user_id INTEGER, question_id TEXT, PRIMARY KEY(user_id, question_id));
CREATE TABLE IF NOT EXISTS notes(user_id INTEGER, question_id TEXT, note TEXT, PRIMARY KEY(user_id, question_id));
CREATE TABLE IF NOT EXISTS legacy(user_id INTEGER, question_id TEXT, seen INTEGER, correct INTEGER,
  PRIMARY KEY(user_id, question_id));
CREATE TABLE IF NOT EXISTS assignments(
  id {PK}, title TEXT NOT NULL, question_ids TEXT NOT NULL,
  due TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports(
  id {PK}, user_id INTEGER, question_id TEXT, reason TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS hidden(question_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)
"""
TABLE_ORDER = ["users", "attempts", "bookmarks", "notes", "legacy", "assignments", "reports", "hidden", "settings"]
SERIAL_TABLES = ["users", "attempts", "assignments", "reports"]


def schema_statements(postgres):
    text = SCHEMA
    for key, local, cloud in [("{PK}", "INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY"),
                              ("{BLOB}", "BLOB", "BYTEA"), ("{REAL}", "REAL", "DOUBLE PRECISION"),
                              ("{NAME}", "UNIQUE COLLATE NOCASE", "")]:
        text = text.replace(key, cloud if postgres else local)
    statements = [s.strip() for s in text.split(";") if s.strip()]
    if postgres:
        statements.append("CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower ON users(lower(username))")
    return statements


@st.cache_resource(show_spinner=False)
def get_engine(url):
    from sqlalchemy import create_engine
    return create_engine(url, pool_size=5, max_overflow=5, pool_pre_ping=True, pool_recycle=300)


def to_dialect(sql, postgres):
    """The app writes SQLite-style SQL; translate the few differences for Postgres."""
    if not postgres:
        return sql
    sql = sql.replace("?", "%s")
    match = re.match(r"\s*INSERT OR IGNORE INTO (.*)$", sql, re.S | re.I)
    return f"INSERT INTO {match.group(1)} ON CONFLICT DO NOTHING" if match else sql


class Conn:
    def __init__(self, raw, postgres):
        self.raw, self.postgres = raw, postgres

    def execute(self, sql, args=(), returning=False):
        if self.postgres:
            from psycopg2.extras import RealDictCursor
            cur = self.raw.cursor(cursor_factory=RealDictCursor)
        else:
            cur = self.raw.cursor()
        sql = to_dialect(sql, self.postgres)
        cur.execute(sql + (" RETURNING id" if returning and self.postgres else ""), tuple(args))
        return cur

    def insert_id(self, sql, args=()):
        """Run an INSERT and return the new row's id, or None if it was ignored as a duplicate."""
        if not self.postgres:
            cur = self.execute(sql, args)
            return cur.lastrowid if cur.rowcount else None
        cur = self.execute(sql, args, returning=True)
        row = cur.fetchone()
        return row["id"] if row else None


_READS = {}   # reads are remembered for one page run, and forgotten whenever something is saved


@contextmanager
def db(write=False):
    if DB_URL:
        raw = get_engine(DB_URL).raw_connection()
    else:
        raw = sqlite3.connect(DB_FILE, timeout=15)
        raw.row_factory = sqlite3.Row
    try:
        yield Conn(raw, bool(DB_URL))
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()
        if write:
            _READS.clear()


@st.cache_resource(show_spinner=False)
def prepare_cloud_schema(url):
    with db(write=True) as con:
        con.execute("SELECT pg_advisory_xact_lock(7291)")   # several visitors may start at once
        for statement in schema_statements(True):
            con.execute(statement)
    return True


def init_db():
    if DB_URL:
        prepare_cloud_schema(DB_URL)
    else:
        with db(write=True) as con:
            for statement in schema_statements(False):
                con.execute(statement)


def query(sql, args=()):
    key = (sql, tuple(args))
    if key not in _READS:
        with db() as con:
            _READS[key] = [dict(r) for r in con.execute(sql, args).fetchall()]
    return [dict(r) for r in _READS[key]]


def execute(sql, args=()):
    with db(write=True) as con:
        con.execute(sql, args)


def is_duplicate(exc):
    return any(c.__name__ in ("IntegrityError", "UniqueViolation") for c in type(exc).__mro__)


def backup_bytes():
    """A portable SQLite copy of everything, whichever database is in use."""
    handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    handle.close()
    path = Path(handle.name)
    try:
        out = sqlite3.connect(path)
        for statement in schema_statements(False):
            out.execute(statement)
        for table in TABLE_ORDER:
            rows = query(f"SELECT * FROM {table}")
            if rows:
                cols = list(rows[0])
                out.executemany(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                [[bytes(v) if isinstance(v, memoryview) else v for v in r.values()] for r in rows])
        out.commit()
        out.close()
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)


def restore_backup(data):
    """Copy an uploaded backup into an EMPTY database. Returns (message, ok)."""
    if query("SELECT 1 FROM users LIMIT 1"):
        return "This database already has accounts, so nothing was changed.", False
    handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    handle.write(data)
    handle.close()
    path = Path(handle.name)
    try:
        src = sqlite3.connect(path)
        src.row_factory = sqlite3.Row
        have = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"users", "attempts"} <= have:
            return "That file is not a Science Bowl Trainer backup.", False
        counts = {}
        with db(write=True) as con:
            for table in TABLE_ORDER:
                if table not in have:
                    continue
                target = [d[0] for d in con.execute(f"SELECT * FROM {table} LIMIT 0").description]
                rows = src.execute(f"SELECT * FROM {table}").fetchall()
                counts[table] = len(rows)
                if not rows:
                    continue
                cols = [c for c in rows[0].keys() if c in target]
                marks = ",".join("?" * len(cols))
                for row in rows:
                    con.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({marks})", [row[c] for c in cols])
            if DB_URL:   # let new rows keep counting up from the restored ids
                for table in SERIAL_TABLES:
                    con.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                                f"(SELECT COALESCE(MAX(id), 0) + 1 FROM {table}), false)")
        src.close()
        return f"Restored {counts.get('users', 0)} accounts and {counts.get('attempts', 0)} attempts.", True
    except sqlite3.DatabaseError:
        return "That file could not be read as a backup.", False
    finally:
        path.unlink(missing_ok=True)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 300_000)


def password_problem(password):
    return "Use at least 6 characters for the password." if len(password) < 6 else None


def create_user(username, display_name, password, role="student"):
    """Return (user_id, None) or (None, error message)."""
    username = clean_cell(username)
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,24}", username):
        return None, "Usernames are 3-24 letters, numbers, dots, dashes or underscores."
    if password_problem(password):
        return None, password_problem(password)
    salt = secrets.token_bytes(16)
    if query("SELECT 1 FROM users WHERE lower(username)=lower(?)", (username,)):
        return None, "That username is taken."
    try:
        with db(write=True) as con:
            uid = con.insert_id("INSERT INTO users(username, display_name, role, salt, password_hash, created_at) "
                                "VALUES(?,?,?,?,?,?)",
                                (username, clean_cell(display_name)[:40] or username, role, salt,
                                 hash_password(password, salt), utc_now()))
    except Exception as exc:
        if is_duplicate(exc):
            return None, "That username is taken."
        raise
    return uid, None


def authenticate(username, password):
    """Return (user_id, None) or (None, error message). Locks for a minute after 5 bad tries."""
    rows = query("SELECT * FROM users WHERE lower(username)=lower(?)", (clean_cell(username),))
    if not rows:
        return None, "Wrong username or password."
    row = rows[0]
    wait = row["locked_until"] - time.time()
    if wait > 0:
        return None, f"Too many tries. Wait {int(wait) + 1} seconds."
    if hmac.compare_digest(hash_password(password, bytes(row["salt"])), bytes(row["password_hash"])):
        execute("UPDATE users SET failed=0, locked_until=0 WHERE id=?", (row["id"],))
        return row["id"], None
    failed = row["failed"] + 1
    execute("UPDATE users SET failed=?, locked_until=? WHERE id=?",
            (0 if failed >= 5 else failed, time.time() + 60 if failed >= 5 else 0, row["id"]))
    return None, "Wrong username or password."


def set_password(user_id, password):
    salt = secrets.token_bytes(16)
    execute("UPDATE users SET salt=?, password_hash=?, failed=0, locked_until=0 WHERE id=?",
            (salt, hash_password(password, salt), user_id))


def get_user(user_id):
    rows = query("SELECT id, username, display_name, role, prefs FROM users WHERE id=?", (user_id,))
    if not rows:
        return None
    user = rows[0]
    try:
        saved = json.loads(user["prefs"])
    except ValueError:
        saved = {}
    user["prefs"] = {**DEFAULT_PREFS, **saved}
    return user


def save_prefs(user_id, prefs):
    execute("UPDATE users SET prefs=? WHERE id=?", (json.dumps(prefs), user_id))


def all_users():
    return query("SELECT id, username, display_name, role, created_at FROM users ORDER BY role, display_name")


def delete_user(user_id):
    with db(write=True) as con:
        for table in ("attempts", "bookmarks", "notes", "legacy", "reports"):
            con.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
        con.execute("DELETE FROM users WHERE id=?", (user_id,))


def get_setting(key, default=""):
    rows = query("SELECT value FROM settings WHERE key=?", (key,))
    return rows[0]["value"] if rows else default


def set_setting(key, value):
    execute("INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)))


ATTEMPT_COLUMNS = ["user_id", "event_id", "session_id", "mode", "question_id", "category", "type", "format",
                   "question", "official_answer", "your_answer", "correct", "status", "buzz_percent",
                   "words_heard", "words_total", "response_seconds", "interrupted", "source_file",
                   "source_url", "created_at"]


def save_attempt(item):
    with db(write=True) as con:
        return con.insert_id(f"INSERT OR IGNORE INTO attempts({','.join(ATTEMPT_COLUMNS)}) "
                             f"VALUES({','.join('?' * len(ATTEMPT_COLUMNS))})",
                             [item.get(c) for c in ATTEMPT_COLUMNS])


def attempts_of(user_id):
    return query("SELECT * FROM attempts WHERE user_id=? ORDER BY created_at, id", (user_id,))


def set_grade(attempt_id, user_id, correct):
    execute("UPDATE attempts SET correct=?, status=? WHERE id=? AND user_id=?",
            (int(correct), "correct" if correct else "incorrect", attempt_id, user_id))


def bookmarks_of(user_id):
    return {r["question_id"] for r in query("SELECT question_id FROM bookmarks WHERE user_id=?", (user_id,))}


def toggle_bookmark(user_id, question_id):
    if question_id in bookmarks_of(user_id):
        execute("DELETE FROM bookmarks WHERE user_id=? AND question_id=?", (user_id, question_id))
    else:
        execute("INSERT OR IGNORE INTO bookmarks VALUES(?,?)", (user_id, question_id))


def notes_of(user_id):
    return {r["question_id"]: r["note"] for r in query("SELECT * FROM notes WHERE user_id=?", (user_id,))}


def save_note(user_id, question_id, note):
    execute("INSERT INTO notes VALUES(?,?,?) ON CONFLICT(user_id, question_id) DO UPDATE SET note=excluded.note",
            (user_id, question_id, note.strip()[:2000]))


def legacy_of(user_id):
    return {r["question_id"]: r for r in query("SELECT * FROM legacy WHERE user_id=?", (user_id,))}


def has_old_data():
    return any(p.exists() for p in (HISTORY_FILE, PROGRESS_FILE, BOOKMARK_FILE))


def import_old_data(user_id):
    """Copy the earlier single-user files into one account. Safe to run twice; files are not changed."""
    history = [h for h in load_json(HISTORY_FILE, []) if isinstance(h, dict)]
    added = 0
    per_question = defaultdict(lambda: [0, 0])
    for index, h in enumerate(history):
        qid = str(h.get("question_id") or "")
        if not qid:
            continue
        per_question[qid][0] += 1
        per_question[qid][1] += h.get("correct") is True
        buzz = float(h.get("buzz_percent") or 0)
        item = {**h, "user_id": user_id, "event_id": str(h.get("event_id") or f"old-{index}"),
                "mode": "practice", "question_id": qid, "category": canonical_category(h.get("category")),
                "correct": int(h.get("correct") is True), "buzz_percent": buzz,
                "interrupted": int(buzz < 100 and h.get("status") != "skipped"),
                "created_at": h.get("timestamp_utc") or utc_now()}
        added += bool(save_attempt(item))
    # Totals that were counted before detailed history existed.
    for qid, record in load_json(PROGRESS_FILE, {}).items():
        if not isinstance(record, dict):
            continue
        seen = int(record.get("seen", 0)) - per_question[qid][0]
        correct = int(record.get("correct", 0)) - per_question[qid][1]
        if seen > 0:
            execute("INSERT INTO legacy VALUES(?,?,?,?) ON CONFLICT(user_id, question_id) "
                    "DO UPDATE SET seen=excluded.seen, correct=excluded.correct",
                    (user_id, qid, seen, max(0, min(seen, correct))))
    for qid in load_json(BOOKMARK_FILE, {}):
        execute("INSERT OR IGNORE INTO bookmarks VALUES(?,?)", (user_id, qid))
    return added

# -----------------------------------------------------------------------------
# STATISTICS
# -----------------------------------------------------------------------------
def local_time(stamp):
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return datetime.now().astimezone()


def question_states(attempts, legacy=None):
    """Per question: totals, latest result and current run of correct answers."""
    states = {}
    for qid, record in (legacy or {}).items():
        missed = record["seen"] - record["correct"]
        states[qid] = {"seen": record["seen"], "missed": missed, "run": 0 if missed else 1,
                       "last_correct": not missed, "last": None}
    for a in attempts:
        s = states.setdefault(a["question_id"],
                              {"seen": 0, "missed": 0, "run": 0, "last_correct": True, "last": None})
        s["seen"] += 1
        s["missed"] += not a["correct"]
        s["run"] = s["run"] + 1 if a["correct"] else 0
        s["last_correct"] = bool(a["correct"])
        s["last"] = a["created_at"]
    return states


REVIEW_GAPS = [0, 1, 3, 7]   # days to wait after 0, 1, 2, 3 correct answers in a row


def due_for_review(states, now=None):
    """Spaced repetition: missed questions come back until answered right four times running."""
    now = now or datetime.now().astimezone()
    due = []
    for qid, s in states.items():
        if not s["missed"] or s["run"] >= len(REVIEW_GAPS):
            continue
        if not s["last"] or local_time(s["last"]) + timedelta(days=REVIEW_GAPS[s["run"]]) <= now:
            due.append(qid)
    return due


def day_streak(attempts, today=None):
    today = today or datetime.now().astimezone().date()
    days = {local_time(a["created_at"]).date() for a in attempts}
    day = today if today in days else today - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def answered_today(attempts):
    today = datetime.now().astimezone().date()
    return sum(local_time(a["created_at"]).date() == today for a in attempts)


def average(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def summarize(attempts, legacy=None):
    legacy = (legacy or {}).values()
    total = len(attempts) + sum(r["seen"] for r in legacy)
    correct = sum(a["correct"] for a in attempts) + sum(r["correct"] for r in legacy)
    early = [a for a in attempts if a["interrupted"] and a["status"] != "skipped"]
    return {"total": total, "correct": correct,
            "accuracy": correct / total if total else None,
            "buzz": average([a["buzz_percent"] for a in attempts if a["correct"]]),
            "early": len(early), "early_right": sum(a["correct"] for a in early),
            "seconds": average([a["response_seconds"] for a in attempts if a["status"] != "skipped"]),
            "streak": day_streak(attempts), "today": answered_today(attempts),
            "points": sum(POINTS.get(a["type"], 0) for a in attempts if a["correct"])}


def subject_rows(attempts):
    groups = defaultdict(list)
    for a in attempts:
        groups[a["category"] or "Unknown"].append(a)
    rows = []
    for subject, items in groups.items():
        s = summarize(items)
        rows.append({"Subject": subject, "Attempts": s["total"], "Accuracy": 100 * s["accuracy"],
                     "Avg buzz when right": s["buzz"],
                     "Interrupts": s["early"],
                     "Interrupt accuracy": 100 * s["early_right"] / s["early"] if s["early"] else None,
                     "Avg answer (s)": s["seconds"]})
    return sorted(rows, key=lambda r: r["Accuracy"])


def longest_run(attempts):
    best = run = 0
    for a in attempts:
        run = run + 1 if a["correct"] else 0
        best = max(best, run)
    return best


def achievements(attempts):
    missed, recovered = set(), set()
    for a in attempts:
        if not a["correct"]:
            missed.add(a["question_id"])
        elif a["question_id"] in missed:
            recovered.add(a["question_id"])
    days = sorted({local_time(a["created_at"]).date() for a in attempts})
    best_days = run = 0
    for i, day in enumerate(days):
        run = run + 1 if i and (day - days[i-1]).days == 1 else 1
        best_days = max(best_days, run)
    goals = [("🔔", "First buzz", "Answer 1 question", len(attempts), 1),
             ("💯", "Century", "Answer 100 questions", len(attempts), 100),
             ("🏔️", "500 club", "Answer 500 questions", len(attempts), 500),
             ("🔥", "On fire", "10 correct in a row", longest_run(attempts), 10),
             ("⚡", "Quick draw", "25 correct interrupts", sum(a["correct"] and a["interrupted"] for a in attempts), 25),
             ("📅", "Week warrior", "Practice 7 days running", best_days, 7),
             ("🌍", "All-rounder", "Correct in 6 subjects", len({a["category"] for a in attempts if a["correct"]}), 6),
             ("💪", "Comeback", "Fix 20 missed questions", len(recovered), 20)]
    return [{"icon": i, "name": n, "goal": g, "have": min(h, need), "need": need} for i, n, g, h, need in goals]


def safe_csv(rows):
    """CSV export that Excel will not run as formulas."""
    if not rows:
        return b""
    def cell(v):
        return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), extrasaction="ignore")
    writer.writeheader()
    writer.writerows({k: cell(v) for k, v in row.items()} for row in rows)
    return buf.getvalue().encode("utf-8-sig")


def study_sheet(title, items):
    """Printable page of missed questions. items: (question dict, note)."""
    esc = html_lib.escape
    blocks = []
    for n, (q, note) in enumerate(items, 1):
        blocks.append(f"<section><h3>{n}. {esc(text_field(q, 'category'))} · {TYPE_LABELS[kind_of(q)]}</h3>"
                      f"<p>{esc(spoken_text(q)).replace(chr(10), '<br>')}</p>"
                      f"<p><b>Answer:</b> {esc(str(q.get('answer') or ''))}</p>"
                      + (f"<p><i>My note:</i> {esc(note)}</p>" if note else "")
                      + f"<small>{esc(source_label(q))}</small></section>")
    return ("<!doctype html><meta charset='utf-8'><title>" + esc(title) + "</title><style>"
            "body{font:15px/1.5 system-ui,sans-serif;max-width:760px;margin:30px auto;padding:0 16px}"
            "section{border-bottom:1px solid #ccc;padding:8px 0;break-inside:avoid}h3{margin:6px 0}</style>"
            f"<h1>{esc(title)}</h1>" + "".join(blocks)).encode("utf-8")


def reset_password_from_terminal():
    """py app.py reset-password USERNAME  (for a coach who forgot their password)."""
    if runtime_exists() or len(sys.argv) < 3 or sys.argv[1] != "reset-password":
        return
    init_db()
    rows = query("SELECT id FROM users WHERE username=?", (sys.argv[2],))
    if not rows:
        sys.exit("No account with that username.")
    password = getpass.getpass("New password: ")
    if password_problem(password):
        sys.exit(password_problem(password))
    set_password(rows[0]["id"], password)
    sys.exit("Password updated.")

# -----------------------------------------------------------------------------
# LOOK AND FEEL
# -----------------------------------------------------------------------------
APP_THEME = "dark"   # change to "light" for a bright projector-friendly look
PALETTES = {
    "dark": {"primaryColor": "#7c6cff", "backgroundColor": "#0b0f1e",
             "secondaryBackgroundColor": "#141a30", "textColor": "#f1f3fc"},
    "light": {"primaryColor": "#5b49e0", "backgroundColor": "#ffffff",
              "secondaryBackgroundColor": "#f3f4fb", "textColor": "#141a30"},
}

APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&display=swap');
h1,h2,h3,[data-testid="stMetricValue"],.hero,.score{font-family:"Space Grotesk",system-ui,sans-serif!important}
.block-container{max-width:1080px;padding-top:4.2rem;padding-bottom:3rem}
[data-testid="stAppDeployButton"]{display:none}
.hero{position:relative;overflow:hidden;border-radius:24px;padding:28px 30px;color:#fff;margin-bottom:6px;
 background:radial-gradient(circle at 88% 20%,rgba(255,90,120,.55),transparent 36%),
 linear-gradient(125deg,#1d1760,#4a39c9 55%,#0f6d8c)}
.hero h1{color:#fff;margin:0;padding:0;font-size:2.1rem;line-height:1.2}
.hero p{margin:6px 0 0;opacity:.9}
.score{display:grid;grid-template-columns:repeat(var(--n,4),1fr);gap:10px}
.score div{border:1px solid rgba(128,140,200,.25);border-radius:16px;padding:10px 12px;text-align:center;
 background:rgba(124,108,255,.09)}
.score span{display:block;font-size:.75rem;opacity:.7;white-space:nowrap}
.score b{font-size:1.45rem;white-space:nowrap}
[data-testid="stMetric"]{border:1px solid rgba(128,140,200,.25);border-radius:16px;padding:12px 16px;
 background:rgba(124,108,255,.09)}
[data-testid="stExpander"] details{border-radius:14px}
.stButton>button,.stDownloadButton>button,.stLinkButton>a,.stFormSubmitButton>button{
 border-radius:12px;font-weight:700;min-height:2.7rem;transition:transform .12s,box-shadow .12s}
.stButton>button:hover,.stDownloadButton>button:hover,.stLinkButton>a:hover,.stFormSubmitButton>button:hover{
 transform:translateY(-2px);box-shadow:0 6px 18px rgba(124,108,255,.28)}
[class*="st-key-mode_"]{border-radius:18px!important;background:rgba(124,108,255,.07)}
[data-testid="stButtonGroup"] button{font-weight:600}
@media(max-width:640px){.hero{padding:20px}.hero h1{font-size:1.6rem}.score{gap:6px}.score b{font-size:1.1rem}
 .score div{padding:8px 4px}}
</style>
"""


def apply_theme():
    """Set the colour theme from code so no extra config file is needed."""
    changed = False
    wanted = {"base": APP_THEME, **PALETTES[APP_THEME]}
    for name, value in wanted.items():
        try:
            if st.config.get_option(f"theme.{name}") != value:
                st.config.set_option(f"theme.{name}", value)
                changed = True
        except Exception:
            pass
    return changed


def hero(title, subtitle):
    st.markdown(f'<div class="hero"><h1>{html_lib.escape(title)}</h1><p>{html_lib.escape(subtitle)}</p></div>',
                unsafe_allow_html=True)


def tiles(items):
    cells = "".join(f"<div><span>{html_lib.escape(str(k))}</span><b>{html_lib.escape(str(v))}</b></div>"
                    for k, v in items)
    st.markdown(f'<div class="score" style="--n:{len(items)}">{cells}</div>', unsafe_allow_html=True)


def percent(value):
    return "—" if value is None else f"{value:.0%}"

# -----------------------------------------------------------------------------
# SHARED STATE AND HELPERS
# -----------------------------------------------------------------------------
PAGES = {}
ctx = {}   # user, questions, lookup for this run


def load_question_bank():
    sources = [p for p in (PRIMARY_FILE, DOE_FILE) if p.exists()]
    questions = load_all_questions(tuple((str(p), p.stat().st_mtime_ns) for p in sources)) if sources else []
    hidden = {r["question_id"] for r in query("SELECT question_id FROM hidden")}
    return [q for q in questions if q["_id"] not in hidden]


def subjects_in_bank():
    return sorted({text_field(q, "category") for q in ctx["questions"]})


def start_session(queue, title, mode="practice", rate=None):
    if not queue:
        st.warning("No questions match that yet. Try a wider selection.")
        return
    st.session_state.run = {"id": uuid.uuid4().hex, "queue": list(queue), "pos": 0,
                            "title": title, "mode": mode, "last": None, "rate": rate}
    st.switch_page(PAGES["practice"])


def sample(pool, count):
    return random.sample(pool, min(int(count), len(pool)))


def pick(label, options, key, format_func=str, default=()):
    """Tap-to-select chips. Nothing selected means everything."""
    if key not in st.session_state:
        st.session_state[key] = [v for v in default if v in options]
    else:
        st.session_state[key] = [v for v in st.session_state[key] if v in options]
    return st.pills(label, options, selection_mode="multi", format_func=format_func, key=key)


def question_card(q, key, states=None, notes=None, attempts=()):
    """One question with its answer, history, note and actions."""
    user = ctx["user"]
    if tournament_of(q):
        st.caption(md(f"🏆 {tournament_of(q)}"))
    st.caption(md(f"📄 {source_label(q)}"))
    last = attempts[-1] if attempts else None
    words = spoken_text(q).split()
    heard = last.get("words_heard") if last else None
    if last and last.get("interrupted") and heard is not None and heard < len(words):
        st.markdown(f"{md(' '.join(words[:heard]))} **🔔** :gray[{md(' '.join(words[heard:]))}]")
        st.caption("🔔 marks where you buzzed last time.")
    else:
        st.markdown(md(spoken_text(q)).replace("\n", "  \n"))
    st.success(f"**Answer:** {md(q.get('answer'))}")
    if attempts:
        for a in reversed(attempts[-6:]):
            st.markdown(f"{'✅' if a['correct'] else '❌'} {local_time(a['created_at']):%b %d, %I:%M %p} · "
                        f"you said **{md(a.get('your_answer') or 'nothing')}** · buzz {a.get('buzz_percent') or 0:.0f}% · "
                        f"{a.get('response_seconds') or 0:.1f}s")
    qid = q["_id"]
    if notes is not None:
        note = st.text_area("My note", value=notes.get(qid, ""), key=f"{key}_note_{qid}",
                            placeholder="Why did I miss this? What should I remember?")
    c = st.columns(4)
    if c[0].button("▶ Practice", key=f"{key}_go_{qid}", width="stretch"):
        start_session([q], "Single question")
    marked = qid in bookmarks_of(user["id"])
    if c[1].button("★ Saved" if marked else "☆ Bookmark", key=f"{key}_bm_{qid}", width="stretch"):
        toggle_bookmark(user["id"], qid)
        st.rerun()
    if notes is not None and c[2].button("💾 Save note", key=f"{key}_save_{qid}", width="stretch"):
        save_note(user["id"], qid, note)
        st.toast("Note saved")
    c[3].link_button("🔎 Google", question_google_url(q.get("question", "")), width="stretch")
    if last and last["user_id"] == user["id"] and last.get("id"):
        label = "Mark my last try as wrong" if last["correct"] else "Actually, I was right"
        if st.button(label, key=f"{key}_fix_{qid}", type="tertiary"):
            set_grade(last["id"], user["id"], not last["correct"])
            st.rerun()
    if str(q.get("source_url", "")).startswith("https://science.osti.gov/"):
        st.markdown(f"[View original DOE PDF]({q['source_url']})")
    if is_flagged(q):
        st.warning("Extraction review: " + md(text_field(q, "review_reasons", "Verify against PDF")))


def question_from_attempt(a):
    """Use the bank copy, or rebuild enough from the saved attempt if the question is gone."""
    return ctx["lookup"].get(a["question_id"]) or {
        "_id": a["question_id"], "category": a.get("category"), "type": a.get("type"),
        "question": a.get("question") or "", "answer": a.get("official_answer") or "",
        "source_file": a.get("source_file") or "", "source_url": a.get("source_url") or ""}


def paged(items, key, size=12):
    pages = max(1, (len(items) + size - 1) // size)
    if st.session_state.get(key, 1) > pages:
        st.session_state[key] = 1
    if pages > 1:
        page = st.number_input(f"Page (of {pages})", 1, pages, key=key)
    else:
        page = 1
    start = (int(page) - 1) * size
    return list(enumerate(items[start:start + size], start + 1))

# -----------------------------------------------------------------------------
# SIGN IN
# -----------------------------------------------------------------------------
def sign_in(user_id):
    st.session_state.clear()
    st.session_state.user_id = user_id
    st.session_state.go_home = True
    st.rerun()


def sign_out():
    st.session_state.clear()
    st.rerun()


def coach_code_ok(typed):
    code = app_secret("COACH_CODE")
    return not code or hmac.compare_digest(typed.strip().encode(), code.encode())


def coach_setup_form(coach_exists):
    code = app_secret("COACH_CODE")
    if code:
        st.caption("Enter the coach code you saved as COACH_CODE in the app's secrets.")
    else:
        st.info("There is no coach yet, so you can create the first coach account here. "
                "Tip: add a `COACH_CODE` secret so nobody else can do this.")
    with st.form("coach_setup"):
        name = st.text_input("Your name")
        username = st.text_input("Username")
        password = st.text_input("Password (6+ characters)", type="password")
        typed = st.text_input("Coach code", type="password") if code else ""
        bring = st.checkbox("Copy the practice history saved by the older version of this app into my account",
                            value=True) if has_old_data() and not coach_exists else False
        if st.form_submit_button("Create coach account", type="primary", width="stretch"):
            if not coach_code_ok(typed):
                st.error("That coach code is not right.")
                return
            uid, error = create_user(username, name, password, "coach")
            if error:
                st.error(error)
                return
            if bring:
                import_old_data(uid)
            sign_in(uid)


def restore_form():
    with st.expander("Restore from a backup file"):
        st.caption("Have a backup (.db) from the coach's **Team → Accounts** page? Restore it here to bring back "
                   "every account and all practice history. This only works while the database is empty, "
                   "so do it before anyone signs up.")
        upload = st.file_uploader("Backup file", type=["db", "sqlite", "sqlite3"], key="restore_file")
        typed = st.text_input("Coach code", type="password", key="restore_code") if app_secret("COACH_CODE") else ""
        if upload and st.button("Restore this backup", type="primary"):
            if not coach_code_ok(typed):
                st.error("That coach code is not right.")
                return
            message, ok = restore_backup(upload.getvalue())
            if ok:
                st.success(message + " You can sign in now.")
                st.rerun()
            else:
                st.error(message)


def page_login():
    users_exist = bool(query("SELECT 1 FROM users LIMIT 1"))
    coach_exists = bool(query("SELECT 1 FROM users WHERE role='coach' LIMIT 1"))
    _, middle, _ = st.columns([1, 2, 1])
    with middle:
        hero("🧪 Science Bowl Trainer", "Buzz in, beat the clock, and turn missed questions into points.")
        if on_temporary_disk():
            st.warning("**Heads up for the coach:** this host erases the app's local files whenever it restarts, "
                       "which deletes accounts. Turn on permanent storage in the coach's **Team → Accounts** tab "
                       "(or the instructions at the top of `app.py`).")
        names = ["Sign in", "Create account"]
        if app_secret("COACH_CODE") or not coach_exists:
            names.append("Coach setup")
        tabs = st.tabs(names)
        with tabs[0]:
            if not users_exist:
                st.info("No accounts exist in this database yet. Create one on the next tab. If you had accounts "
                        "before, the app's storage was reset; restore a backup below.")
            with st.form("login"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in", type="primary", width="stretch"):
                    uid, error = authenticate(username, password)
                    if error:
                        st.error(error)
                    else:
                        sign_in(uid)
        with tabs[1], st.form("signup"):
            name = st.text_input("Your name")
            username = st.text_input("Choose a username")
            password = st.text_input("Choose a password (6+ characters)", type="password")
            code = get_setting("join_code")
            typed = st.text_input("Team code (ask your coach)") if code else ""
            if st.form_submit_button("Create account", type="primary", width="stretch"):
                if code and typed.strip().casefold() != code.casefold():
                    st.error("That team code is not right.")
                else:
                    uid, error = create_user(username, name, password)
                    if error:
                        st.error(error)
                    else:
                        sign_in(uid)
        if len(tabs) > 2:
            with tabs[2]:
                coach_setup_form(coach_exists)
        if not users_exist:
            restore_form()

# -----------------------------------------------------------------------------
# HOME
# -----------------------------------------------------------------------------
def mode_card(column, key, title, text, button, disabled=False, primary=False):
    with column.container(border=True, key=f"mode_{key}", height="stretch"):
        st.markdown(f"#### {title}")
        st.caption(text)
        return st.button(button, key=f"go_{key}", width="stretch", disabled=disabled,
                         type="primary" if primary else "secondary")


def page_home():
    user, questions = ctx["user"], ctx["questions"]
    prefs = user["prefs"]
    attempts, legacy = attempts_of(user["id"]), legacy_of(user["id"])
    s = summarize(attempts, legacy)
    goal = max(1, int(prefs["daily_goal"]))
    hero(f"Ready to buzz, {user['display_name'].split()[0]}?",
         f"{s['today']} of {goal} questions toward today's goal" + (" · goal reached! 🎉" if s["today"] >= goal else ""))
    st.progress(min(1.0, s["today"] / goal))
    if user["role"] == "coach" and on_temporary_disk():
        st.warning("Your data is being saved on this host's temporary disk and will disappear when the app "
                   "restarts. Open **Team → Accounts** to turn on permanent storage.")
    tiles([("Day streak", f"🔥 {s['streak']}"), ("Accuracy", percent(s["accuracy"])),
           ("Answered", f"{s['total']:,}"), ("Points", f"{s['points']:,}")])
    if not questions:
        st.info("No questions are loaded yet. " + ("Open **Team → Import questions**." if user["role"] == "coach"
                                                   else "Ask your coach to import them."))
        return

    run = st.session_state.get("run")
    if run and run["pos"] < len(run["queue"]):
        if st.button(f"⏯ Resume: {run['title']} (question {run['pos'] + 1} of {len(run['queue'])})", width="stretch"):
            st.switch_page(PAGES["practice"])

    assigned = query("SELECT * FROM assignments ORDER BY id DESC")
    if assigned:
        st.subheader("📌 From your coach")
        for a in assigned:
            ids = [i for i in json.loads(a["question_ids"]) if i in ctx["lookup"]]
            done = {x["question_id"] for x in attempts if x["mode"] == f"assignment:{a['id']}"}
            left = [ctx["lookup"][i] for i in ids if i not in done]
            with st.container(border=True):
                c1, c2 = st.columns([3, 1], vertical_alignment="center")
                c1.markdown(f"**{md(a['title'])}**" + (f" · due {md(a['due'])}" if a["due"] else ""))
                c1.progress((len(ids) - len(left)) / max(1, len(ids)), text=f"{len(ids) - len(left)} of {len(ids)} done")
                if c2.button("Start" if len(left) == len(ids) else "Continue", key=f"assign_{a['id']}",
                             disabled=not left, width="stretch", type="primary"):
                    start_session(left, a["title"], f"assignment:{a['id']}")

    st.subheader("Jump in")
    pool = filter_pool(questions, prefs["subjects"], prefs["types"], prefs["formats"], prefs["years"],
                       prefs["include_flagged"])
    states = question_states(attempts, legacy)
    due = [ctx["lookup"][i] for i in due_for_review(states) if i in ctx["lookup"]]
    missed = [ctx["lookup"][i] for i, st_ in states.items() if st_["missed"] and not st_["last_correct"]
              and i in ctx["lookup"]]
    marked = [ctx["lookup"][i] for i in bookmarks_of(user["id"]) if i in ctx["lookup"]]
    rows = subject_rows(attempts)
    a, b, c = st.columns(3)
    if mode_card(a, "quick", "🚀 Quick practice", f"{prefs['length']} questions using your default subjects.",
                 "Start", disabled=not pool, primary=True):
        start_session(sample(pool, prefs["length"]), "Quick practice")
    pairs = build_match(filter_pool(questions, prefs["subjects"], [], prefs["formats"], prefs["years"],
                                    prefs["include_flagged"]), 10)
    if mode_card(b, "match", "🏆 Match mode", "10 toss-ups. Get one right to earn its bonus. Watch the interrupt penalty.",
                 "Play", disabled=not pairs):
        start_session(pairs, "Match mode", "match")
    if mode_card(c, "smart", "🧠 Smart review", f"Missed questions due today: {len(due)}. They come back at spaced intervals.",
                 "Review", disabled=not due):
        start_session(due[:20], "Smart review", "smart")
    d, e, f = st.columns(3)
    if mode_card(d, "missed", "🔁 Fix my misses", f"{len(missed)} you got wrong last time.", "Retry", disabled=not missed):
        start_session(sample(missed, 20), "Fix my misses", "missed")
    weak = next((r["Subject"] for r in rows if r["Attempts"] >= 3), None)
    weak_pool = [q for q in questions if text_field(q, "category") == weak and not is_flagged(q)]
    if mode_card(e, "weak", "🎯 Weak spot", f"Your lowest subject is {weak}." if weak else
                 "Answer a few questions and this finds your weakest subject.", "Drill 10", disabled=not weak_pool):
        start_session(sample(weak_pool, 10), f"Weak spot: {weak}", "drill")
    if mode_card(f, "marks", "★ Bookmarks", f"{len(marked)} questions you saved.", "Practice", disabled=not marked):
        start_session(sample(marked, 25), "Bookmarks", "bookmarks")

    st.subheader("One subject")
    names = subjects_in_bank()
    for start in range(0, len(names), 4):
        for column, name in zip(st.columns(4), names[start:start + 4]):
            if column.button(name, key=f"subject_{name}", width="stretch"):
                chosen = filter_pool(questions, [name], prefs["types"], prefs["formats"], prefs["years"],
                                     prefs["include_flagged"])
                start_session(sample(chosen, prefs["length"]), name, "drill")

# -----------------------------------------------------------------------------
# PRACTICE
# -----------------------------------------------------------------------------
def set_setup(subjects, types, formats, years):
    st.session_state.setup_subjects = list(subjects)
    st.session_state.setup_types = list(types)
    st.session_state.setup_formats = list(formats)
    st.session_state.setup_years = list(years)


def builder():
    user, questions = ctx["user"], ctx["questions"]
    prefs = user["prefs"]
    st.subheader("Build a session")
    st.caption("Tap what you want. A row with nothing selected means everything.")
    c1, c2, _ = st.columns([1, 1, 2])
    c1.button("★ My defaults", width="stretch", on_click=set_setup,
              args=(prefs["subjects"], prefs["types"], prefs["formats"], prefs["years"]))
    c2.button("✕ Clear all", width="stretch", on_click=set_setup, args=([], [], [], []))
    subjects = pick("Subjects", subjects_in_bank(), "setup_subjects", default=prefs["subjects"])
    a, b = st.columns(2)
    with a:
        types = pick("Question type", TYPES, "setup_types", TYPE_LABELS.get, prefs["types"])
    with b:
        formats = pick("Answer format", FORMATS, "setup_formats", FORMAT_LABELS.get, prefs["formats"])
    all_years = sorted({text_field(q, "year") for q in questions})
    with st.expander("Years, question pool and more"):
        years = pick("Years", all_years, "setup_years", default=prefs["years"])
        st.session_state.setdefault("setup_which", "All")
        which = st.segmented_control("Questions to use", ["All", "Never seen", "Missed", "Bookmarked"],
                                     key="setup_which") or "All"
        st.session_state.setdefault("setup_flagged", prefs["include_flagged"])
        flagged = st.checkbox("Include questions flagged by the importer", key="setup_flagged")
    a, b = st.columns(2)
    lengths = sorted({5, 10, 20, 25, 50, int(prefs["length"])})
    st.session_state.setdefault("setup_length", int(prefs["length"]))
    length = a.segmented_control("Length", lengths, key="setup_length") or int(prefs["length"])
    st.session_state.setdefault("setup_rate", float(prefs["rate"]))
    rate = b.slider("Reading speed (words per second)", 1.0, 9.0, step=0.5, key="setup_rate")
    match = st.toggle("Match mode (toss-up, then its bonus if you get it)", key="setup_match")

    pool = filter_pool(questions, subjects, [] if match else types, formats, years, flagged)
    states = question_states(attempts_of(user["id"]), legacy_of(user["id"]))
    marks = bookmarks_of(user["id"])
    if which == "Never seen":
        pool = [q for q in pool if q["_id"] not in states]
    elif which == "Missed":
        pool = [q for q in pool if states.get(q["_id"], {}).get("missed")]
    elif which == "Bookmarked":
        pool = [q for q in pool if q["_id"] in marks]
    queue_preview = build_match(pool, length) if match else pool
    st.caption(f"**{len(pool):,}** questions match.")
    if match and pool and not queue_preview:
        st.warning("Match mode needs toss-ups and bonuses in the same subjects.")
    go, keep = st.columns([2, 1])
    if go.button("▶ Start session", type="primary", width="stretch", disabled=not queue_preview):
        if match:
            start_session(build_match(pool, length), "Match mode", "match", rate)
        start_session(sample(pool, length), "Custom session", rate=rate)
    if keep.button("💾 Save as my defaults", width="stretch"):
        save_prefs(user["id"], {**prefs, "subjects": subjects, "types": types, "formats": formats,
                                "years": years, "length": length, "rate": rate, "include_flagged": flagged})
        st.toast("Saved. These load every time you sign in.")


def advance(run):
    step = 1
    q = run["queue"][run["pos"]]
    # In a match the bonus is only read to the side that got the toss-up.
    if run["mode"] == "match" and kind_of(q) == "TOSSUP" and not (run["last"] or {}).get("correct"):
        step = 2
    run["pos"] += step
    run["last"] = None
    st.rerun()


def record_event(event, q, run):
    status = str(event.get("status") or "incorrect")
    if status not in {"correct", "incorrect", "timeout", "skipped"}:
        status = "incorrect"
    correct = event.get("correct") is True and status == "correct"

    def num(name, cap):
        try:
            return round(max(0.0, min(cap, float(event.get(name) or 0))), 2)
        except (TypeError, ValueError):
            return 0.0

    item = {"user_id": ctx["user"]["id"], "event_id": str(event.get("event_id") or uuid.uuid4()),
            "session_id": run["id"], "mode": run["mode"], "question_id": q["_id"],
            "category": text_field(q, "category"), "type": kind_of(q), "format": format_of(q),
            "question": q.get("question", ""), "official_answer": q.get("answer", ""),
            "your_answer": str(event.get("your_answer") or "")[:2000], "correct": int(correct),
            "status": status, "buzz_percent": num("buzz_percent", 100),
            "words_heard": int(num("words_heard", 5000)), "words_total": int(num("words_total", 5000)),
            "response_seconds": num("response_seconds", 1800),
            "interrupted": int(event.get("interrupted") is True),
            "source_file": q.get("source_file", ""), "source_url": q.get("source_url", ""),
            "created_at": utc_now()}
    item["id"] = save_attempt(item)
    if item["id"]:
        run["last"] = item
    return bool(item["id"])


def session_results(run):
    return query("SELECT * FROM attempts WHERE user_id=? AND session_id=? ORDER BY id",
                 (ctx["user"]["id"], run["id"]))


def opponent_points(results):
    return 4 * sum(1 for a in results if a["type"] == "TOSSUP" and a["interrupted"] and not a["correct"]
                   and a["status"] != "skipped")


def summary_screen(run):
    results = session_results(run)
    s = summarize(results)
    hero("🏁 Session complete", run["title"])
    if results and s["correct"] == s["total"]:
        st.balloons()
    if run["mode"] == "match":
        them = opponent_points(results)
        tiles([("Your points", s["points"]), ("Opponents (your interrupts)", them),
               ("Result", "You win 🏆" if s["points"] > them else "Keep training")])
    tiles([("Correct", f"{s['correct']} / {s['total']}"), ("Accuracy", percent(s["accuracy"])),
           ("Points", s["points"]), ("Avg buzz when right", "—" if s["buzz"] is None else f"{s['buzz']:.0f}%")])
    if results:
        st.dataframe(pd.DataFrame([{"Result": "✅" if a["correct"] else "❌", "Subject": a["category"],
                                    "Question": a["question"], "Your answer": a["your_answer"] or "—",
                                    "Official answer": a["official_answer"]} for a in results]),
                     width="stretch", hide_index=True)
    missed = {a["question_id"] for a in results if not a["correct"]}
    retry = [q for q in run["queue"] if q["_id"] in missed]
    a, b, c = st.columns(3)
    if a.button(f"🔁 Retry {len(retry)} missed", type="primary", disabled=not retry, width="stretch"):
        start_session(retry, "Retry", "missed")
    if b.button("⚙ Build another", width="stretch"):
        del st.session_state.run
        st.rerun()
    if c.button("🏠 Home", width="stretch"):
        del st.session_state.run
        st.switch_page(PAGES["home"])


def page_practice():
    user = ctx["user"]
    run = st.session_state.get("run")
    if not ctx["questions"]:
        st.info("No questions are loaded yet.")
        return
    if not run:
        builder()
        return
    if run["pos"] >= len(run["queue"]):
        summary_screen(run)
        return

    q = run["queue"][run["pos"]]
    pos = run["pos"]
    results = session_results(run)
    s = summarize(results)
    streak = 0
    for a in reversed(results):
        if not a["correct"]:
            break
        streak += 1
    if run["mode"] == "match":
        tiles([("Toss-up", f"{pos // 2 + 1} / {len(run['queue']) // 2}"), ("You", s["points"]),
               ("Opponents", opponent_points(results)), ("Streak", f"🔥 {streak}" if streak >= 3 else streak)])
    else:
        tiles([("Question", f"{pos + 1} / {len(run['queue'])}"), ("Correct", f"{s['correct']} / {s['total']}"),
               ("Points", s["points"]), ("Streak", f"🔥 {streak}" if streak >= 3 else streak)])
    st.progress((pos + bool(run["last"])) / len(run["queue"]), text=run["title"])

    instance_id = f"{run['id']}:{pos}"
    saved = run["last"]
    # A fixed key keeps the player (and keyboard focus) in place between questions.
    event = ctx["reader"](
        question_id=q["_id"], instance_id=instance_id, question=q.get("question", ""),
        answer=q.get("answer", ""), subject=text_field(q, "category"), kind=kind_of(q),
        format=format_of(q).title(), options=options_of(q), source=source_label(q), tournament=tournament_of(q),
        words_per_second=float(run.get("rate") or user["prefs"]["rate"]),
        auto_grade=bool(user["prefs"]["auto_grade"]),
        saved={k: saved[k] for k in ("correct", "status", "your_answer", "words_heard")} if saved else None,
        is_last=pos >= len(run["queue"]) - 1, key="sb_player", default=None)
    if isinstance(event, dict) and event.get("instance_id") == instance_id:
        if event.get("event") == "graded" and not saved and record_event(event, q, run):
            st.rerun()
        if event.get("event") == "next" and saved:
            advance(run)

    c = st.columns(4)
    marked = q["_id"] in bookmarks_of(user["id"])
    if c[0].button("★ Saved" if marked else "☆ Bookmark", width="stretch"):
        toggle_bookmark(user["id"], q["_id"])
        st.rerun()
    if saved:
        if c[1].button("Mark as wrong" if saved["correct"] else "I was right", width="stretch",
                       help="Change how this attempt was graded"):
            set_grade(saved["id"], user["id"], not saved["correct"])
            saved["correct"] = int(not saved["correct"])
            saved["status"] = "correct" if saved["correct"] else "incorrect"
            st.rerun()
    else:
        c[1].button("I was right", width="stretch", disabled=True)
    with c[2].popover("⚑ Report", width="stretch"):
        reason = st.text_input("What is wrong with this question?", key=f"reason_{instance_id}")
        if st.button("Send to coach", disabled=not reason.strip()):
            execute("INSERT INTO reports(user_id, question_id, reason, created_at) VALUES(?,?,?,?)",
                    (user["id"], q["_id"], reason.strip()[:500], utc_now()))
            st.toast("Sent to your coach")
    if c[3].button("⏹ End", width="stretch", help="End the session and see your results"):
        run["pos"] = len(run["queue"])
        st.rerun()

# -----------------------------------------------------------------------------
# REVIEW
# -----------------------------------------------------------------------------
def page_review():
    user = ctx["user"]
    attempts, legacy = attempts_of(user["id"]), legacy_of(user["id"])
    states = question_states(attempts, legacy)
    by_question = defaultdict(list)
    for a in attempts:
        by_question[a["question_id"]].append(a)
    notes, marks = notes_of(user["id"]), bookmarks_of(user["id"])
    tab_missed, tab_cards, tab_marks, tab_all = st.tabs(["❌ Missed", "🃏 Flashcards", "★ Bookmarks", "📜 All attempts"])

    missed = []
    for qid, state in states.items():
        if state["missed"]:
            if qid in ctx["lookup"]:
                missed.append(ctx["lookup"][qid])
            elif by_question[qid]:
                missed.append(question_from_attempt(by_question[qid][-1]))
    missed.sort(key=lambda q: states[q["_id"]]["last"] or "", reverse=True)

    with tab_missed:
        if not missed:
            st.info("Nothing missed yet. Go buzz on some questions.")
        else:
            subjects = pick("Subjects", sorted({text_field(q, "category") for q in missed}), "missed_subjects")
            a, b = st.columns([1, 2])
            still = a.toggle("Only ones I still get wrong", key="missed_still")
            term = b.text_input("Search", key="missed_term", placeholder="Search questions, answers or notes")
            shown = [q for q in missed
                     if (not subjects or text_field(q, "category") in subjects)
                     and (not still or not states[q["_id"]]["last_correct"])
                     and term.casefold() in f"{q.get('question')} {q.get('answer')} {notes.get(q['_id'], '')}".casefold()]
            st.caption(f"{len(shown):,} questions")
            a, b, c = st.columns(3)
            if a.button("▶ Practice these (up to 20)", type="primary", disabled=not shown, width="stretch"):
                start_session(sample(shown, 20), "Missed questions", "missed")
            b.download_button("🖨 Printable study sheet", study_sheet("My missed questions",
                              [(q, notes.get(q["_id"], "")) for q in shown]), "study_sheet.html",
                              "text/html", width="stretch", disabled=not shown)
            c.download_button("⬇ Spreadsheet (CSV)", safe_csv(
                [{"subject": text_field(q, "category"), "question": spoken_text(q), "answer": q.get("answer"),
                  "times_missed": states[q["_id"]]["missed"], "note": notes.get(q["_id"], "")} for q in shown]),
                              "missed_questions.csv", "text/csv", width="stretch", disabled=not shown)
            for i, q in paged(shown, "missed_page"):
                state = states[q["_id"]]
                icon = "🟢" if state["last_correct"] else "🔴"
                title = f"{icon} {i}. {text_field(q, 'category')} · missed {state['missed']}× · {clean_cell(q.get('question'))[:80]}…"
                with st.expander(md(title)):
                    question_card(q, "missed", states, notes, by_question[q["_id"]])

    with tab_cards:
        if not missed:
            st.info("Flashcards are made from your missed questions.")
        else:
            index = st.session_state.get("card_index", 0) % len(missed)
            q = missed[index]
            st.caption(md(f"Card {index + 1} of {len(missed)} · {text_field(q, 'category')} · {source_label(q)}"))
            with st.container(border=True):
                st.markdown("#### " + md(spoken_text(q)).replace("\n", "  \n"))
                if st.session_state.get("card_open") == q["_id"]:
                    st.success(f"**{md(q.get('answer'))}**")
                    if notes.get(q["_id"]):
                        st.info(md(notes[q["_id"]]))
            a, b, c = st.columns(3)
            if a.button("← Back", width="stretch"):
                st.session_state.card_index = index - 1
                st.rerun()
            if b.button("👁 Show answer", type="primary", width="stretch"):
                st.session_state.card_open = q["_id"]
                st.rerun()
            if c.button("Next →", width="stretch"):
                st.session_state.card_index = index + 1
                st.rerun()

    with tab_marks:
        saved = [ctx["lookup"][i] for i in marks if i in ctx["lookup"]]
        if not saved:
            st.info("Tap ☆ Bookmark on any question to keep it here.")
        else:
            if st.button("▶ Practice bookmarks", type="primary"):
                start_session(sample(saved, 25), "Bookmarks", "bookmarks")
            for i, q in paged(saved, "mark_page"):
                with st.expander(md(f"{i}. {text_field(q, 'category')} · {clean_cell(q.get('question'))[:90]}…")):
                    question_card(q, "mark", states, notes, by_question[q["_id"]])

    with tab_all:
        if not attempts:
            st.info("Your attempts will show up here.")
        else:
            subjects = pick("Subjects", sorted({a["category"] for a in attempts}), "all_subjects")
            results = pick("Results", ["correct", "incorrect", "timeout", "skipped"], "all_results", str.title)
            shown = [a for a in reversed(attempts)
                     if (not subjects or a["category"] in subjects) and (not results or a["status"] in results)]
            st.download_button("⬇ Export as CSV", safe_csv(shown), "my_history.csv", "text/csv", disabled=not shown)
            for i, a in paged(shown, "all_page"):
                title = (f"{'✅' if a['correct'] else '❌'} {local_time(a['created_at']):%b %d %I:%M %p} · "
                         f"{a['category']} · {clean_cell(a['question'])[:70]}…")
                with st.expander(md(title)):
                    question_card(question_from_attempt(a), f"all{a['id']}", attempts=[a])

# -----------------------------------------------------------------------------
# STATS
# -----------------------------------------------------------------------------
def stats_view(user_id):
    attempts, legacy = attempts_of(user_id), legacy_of(user_id)
    if not attempts and not legacy:
        st.info("No practice saved yet.")
        return
    s = summarize(attempts, legacy)
    tiles([("Answered", f"{s['total']:,}"), ("Accuracy", percent(s["accuracy"])),
           ("Avg buzz when right", "—" if s["buzz"] is None else f"{s['buzz']:.0f}%"),
           ("Interrupts right", f"{s['early_right']} / {s['early']}")])
    tiles([("Avg answer time", "—" if s["seconds"] is None else f"{s['seconds']:.1f}s"),
           ("Day streak", f"🔥 {s['streak']}"), ("Best run", longest_run(attempts)), ("Points", f"{s['points']:,}")])
    if not attempts:
        return
    early_rate = s["early_right"] / s["early"] if s["early"] else None
    if s["early"] >= 10 and early_rate < 0.6:
        st.warning(f"Only {early_rate:.0%} of interrupts are right. Try waiting a few more words before buzzing.")
    elif s["early"] >= 10 and early_rate > 0.85 and (s["buzz"] or 0) > 75:
        st.success("Your interrupts are very accurate. You can afford to buzz earlier.")

    st.subheader("Where you buzz")
    buckets = ["0-20%", "20-40%", "40-60%", "60-80%", "80-99%", "Full read"]
    counts = {(b, r): 0 for b in buckets for r in ("Right", "Wrong")}
    for a in attempts:
        if a["status"] != "skipped":
            pct = a["buzz_percent"] or 0
            counts[(buckets[5] if pct >= 100 else buckets[min(4, int(pct // 20))],
                    "Right" if a["correct"] else "Wrong")] += 1
    chart = pd.DataFrame([{"Buzz point": b, "Result": r, "Questions": n} for (b, r), n in counts.items()])
    st.altair_chart(alt.Chart(chart).mark_bar(cornerRadius=4).encode(
        x=alt.X("Buzz point:N", sort=buckets, axis=alt.Axis(labelAngle=0, title=None)),
        y=alt.Y("Questions:Q"),
        color=alt.Color("Result:N", scale=alt.Scale(domain=["Right", "Wrong"], range=["#3ddc97", "#ff7085"]),
                        legend=alt.Legend(orient="top", title=None))), width="stretch")

    st.subheader("By subject")
    st.dataframe(pd.DataFrame(subject_rows(attempts)), hide_index=True, width="stretch", column_config={
        "Accuracy": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
        "Avg buzz when right": st.column_config.NumberColumn(format="%.0f%%"),
        "Interrupt accuracy": st.column_config.NumberColumn(format="%.0f%%"),
        "Avg answer (s)": st.column_config.NumberColumn(format="%.1f")})

    st.subheader("Last 14 days")
    today = datetime.now().astimezone().date()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    per_day = []
    for day in days:
        items = [a for a in attempts if local_time(a["created_at"]).date() == day]
        right = sum(a["correct"] for a in items)
        per_day += [{"Day": f"{day:%m/%d}", "Result": "Right", "Questions": right},
                    {"Day": f"{day:%m/%d}", "Result": "Wrong", "Questions": len(items) - right}]
    st.altair_chart(alt.Chart(pd.DataFrame(per_day)).mark_bar(cornerRadius=3).encode(
        x=alt.X("Day:O", axis=alt.Axis(labelAngle=0, title=None)), y="Questions:Q",
        color=alt.Color("Result:N", scale=alt.Scale(domain=["Right", "Wrong"], range=["#3ddc97", "#ff7085"]),
                        legend=None)), width="stretch")


def page_stats():
    stats_view(ctx["user"]["id"])
    st.subheader("Achievements")
    earned = achievements(attempts_of(ctx["user"]["id"]))
    for start in range(0, len(earned), 4):
        for column, a in zip(st.columns(4), earned[start:start + 4]):
            with column.container(border=True, height="stretch"):
                done = a["have"] >= a["need"]
                st.markdown(f"### {a['icon'] if done else '🔒'}")
                st.markdown(f"**{a['name']}**")
                st.caption(a["goal"])
                st.progress(a["have"] / a["need"], text=f"{a['have']} / {a['need']}")

# -----------------------------------------------------------------------------
# QUESTION BANK
# -----------------------------------------------------------------------------
def page_bank():
    user, questions = ctx["user"], ctx["questions"]
    term = st.text_input("Search", key="bank_term",
                         placeholder="e.g. mitochondria, angular momentum, periodic table, Maxwell...")
    subjects = pick("Subjects", subjects_in_bank(), "bank_subjects")
    a, b = st.columns(2)
    with a:
        types = pick("Type", TYPES, "bank_types", TYPE_LABELS.get)
    with b:
        formats = pick("Format", FORMATS, "bank_formats", FORMAT_LABELS.get)
    with st.expander("Year and source"):
        years = pick("Years", sorted({text_field(q, "year") for q in questions}), "bank_years")
        sources = pick("Sources", sorted({text_field(q, "source", "Unspecified") for q in questions}), "bank_sources")
    needle = term.casefold().strip()
    found = []
    for q in filter_pool(questions, subjects, types, formats, years, include_flagged=True):
        if sources and text_field(q, "source", "Unspecified") not in sources:
            continue
        hay = [q.get("question"), q.get("answer"), q.get("category"), q.get("source_file")]
        hay += [o["text"] for o in options_of(q)]
        if needle and needle not in " ".join(str(v or "") for v in hay).casefold():
            continue
        found.append(q)
    st.caption(f"{len(found):,} matching questions")
    if st.button("▶ Practice 20 of these", type="primary", disabled=not found):
        start_session(sample(found, 20), "Search results")
    attempts = attempts_of(user["id"])
    states = question_states(attempts, legacy_of(user["id"]))
    notes = notes_of(user["id"])
    for i, q in paged(found, "bank_page"):
        title = f"{i}. {text_field(q, 'category')} · {TYPE_LABELS[kind_of(q)]} · {clean_cell(q.get('question'))[:100]}"
        with st.expander(md(title)):
            question_card(q, "bank", states, notes, [a for a in attempts if a["question_id"] == q["_id"]])

# -----------------------------------------------------------------------------
# TEAM
# -----------------------------------------------------------------------------
def leaderboard():
    days = st.segmented_control("Period", ["This week", "All time"], default="This week", key="board_period")
    since = datetime.now().astimezone() - timedelta(days=7)
    rows = []
    for u in all_users():
        if u["role"] != "student":
            continue
        items = [a for a in attempts_of(u["id"]) if days == "All time" or local_time(a["created_at"]) >= since]
        s = summarize(items)
        rows.append({"Name": u["display_name"], "Points": s["points"], "Correct": s["correct"],
                     "Answered": s["total"], "Accuracy": percent(s["accuracy"]), "Day streak": s["streak"]})
    rows.sort(key=lambda r: (-r["Points"], -r["Correct"]))
    for rank, row in enumerate(rows):
        row["Name"] = ["🥇 ", "🥈 ", "🥉 "][rank] + row["Name"] if rank < 3 and row["Points"] else row["Name"]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.info("No students have signed up yet.")


def coach_overview():
    students = [u for u in all_users() if u["role"] == "student"]
    rows, everything = [], []
    for u in students:
        items = attempts_of(u["id"])
        everything += [{"student": u["display_name"], **a} for a in items]
        s = summarize(items, legacy_of(u["id"]))
        weak = next((r["Subject"] for r in subject_rows(items) if r["Attempts"] >= 3), "—")
        rows.append({"Student": u["display_name"], "Answered": s["total"], "Accuracy": percent(s["accuracy"]),
                     "Interrupts right": f"{s['early_right']}/{s['early']}", "Weakest": weak,
                     "Last practiced": f"{local_time(items[-1]['created_at']):%b %d}" if items else "never"})
    if not rows:
        st.info("Share the app with your students. They appear here after creating an account.")
        return
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if everything:
        team = subject_rows(everything)
        st.markdown("**Team accuracy by subject**")
        st.altair_chart(alt.Chart(pd.DataFrame(team)).mark_bar(cornerRadius=4, color="#7c6cff").encode(
            x=alt.X("Accuracy:Q", scale=alt.Scale(domain=[0, 100])), y=alt.Y("Subject:N", sort="x", title=None)),
            width="stretch")
        misses = defaultdict(lambda: [0, None])
        for a in everything:
            if not a["correct"]:
                misses[a["question_id"]][0] += 1
                misses[a["question_id"]][1] = a
        hardest = sorted(misses.values(), key=lambda v: -v[0])[:10]
        if hardest:
            st.markdown("**Questions the team misses most**")
            st.dataframe(pd.DataFrame([{"Misses": n, "Subject": a["category"], "Question": a["question"],
                                        "Answer": a["official_answer"]} for n, a in hardest]),
                         hide_index=True, width="stretch")
            review = [ctx["lookup"][a["question_id"]] for _, a in hardest if a["question_id"] in ctx["lookup"]]
            if st.button("▶ Run these as a team review", disabled=not review):
                start_session(review, "Team review")
        st.download_button("⬇ Export every attempt (CSV)", safe_csv(everything), "team_attempts.csv", "text/csv")


def coach_student():
    students = [u for u in all_users() if u["role"] == "student"]
    if not students:
        st.info("No students yet.")
        return
    by_id = {u["id"]: u for u in students}
    uid = st.selectbox("Student", list(by_id), format_func=lambda i: by_id[i]["display_name"])
    stats_view(uid)
    recent = [a for a in reversed(attempts_of(uid)) if not a["correct"]][:25]
    if recent:
        st.markdown("**Recent misses**")
        st.dataframe(pd.DataFrame([{"When": f"{local_time(a['created_at']):%b %d %I:%M %p}", "Subject": a["category"],
                                    "Question": a["question"], "They said": a["your_answer"] or "—",
                                    "Answer": a["official_answer"], "Buzz %": a["buzz_percent"]} for a in recent]),
                     hide_index=True, width="stretch")


def coach_assignments():
    st.markdown("**New assignment**")
    title = st.text_input("Title", placeholder="Friday physics warm-up", key="as_title")
    subjects = pick("Subjects", subjects_in_bank(), "as_subjects")
    types = pick("Type", TYPES, "as_types", TYPE_LABELS.get)
    a, b = st.columns(2)
    count = a.number_input("Number of questions", 1, 100, 15)
    due = b.date_input("Due date (optional)", value=None)
    pool = filter_pool(ctx["questions"], subjects, types)
    if st.button("📌 Assign to the team", type="primary", disabled=not (title.strip() and pool)):
        execute("INSERT INTO assignments(title, question_ids, due, created_at) VALUES(?,?,?,?)",
                (title.strip()[:80], json.dumps([q["_id"] for q in sample(pool, count)]),
                 f"{due:%a %b %d}" if due else "", utc_now()))
        st.toast("Assigned")
        st.rerun()
    students = [u for u in all_users() if u["role"] == "student"]
    histories = {u["id"]: attempts_of(u["id"]) for u in students}
    for item in query("SELECT * FROM assignments ORDER BY id DESC"):
        total = len(json.loads(item["question_ids"]))
        with st.expander(md(f"{item['title']} · {total} questions" + (f" · due {item['due']}" if item["due"] else ""))):
            table = []
            for u in students:
                done = [a for a in histories[u["id"]] if a["mode"] == f"assignment:{item['id']}"]
                first = {}
                for a in done:
                    first.setdefault(a["question_id"], a["correct"])
                table.append({"Student": u["display_name"], "Done": f"{len(first)} / {total}",
                              "Accuracy": percent(sum(first.values()) / len(first) if first else None)})
            if table:
                st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
            if st.button("Delete assignment", key=f"del_as_{item['id']}"):
                execute("DELETE FROM assignments WHERE id=?", (item["id"],))
                st.rerun()


def coach_reports():
    reports = query("SELECT r.*, u.display_name FROM reports r LEFT JOIN users u ON u.id=r.user_id ORDER BY r.id DESC")
    if not reports:
        st.info("No problem reports.")
    for r in reports:
        q = ctx["lookup"].get(r["question_id"])
        with st.container(border=True):
            st.markdown(f"**{md(r['display_name'] or 'Unknown')}:** {md(r['reason'])}")
            if q:
                st.markdown(md(spoken_text(q)).replace("\n", "  \n"))
                st.caption(md(f"Answer: {q.get('answer')} · {source_label(q)}"))
            a, b = st.columns(2)
            if a.button("Hide this question from practice", key=f"hide_{r['id']}", width="stretch"):
                execute("INSERT OR IGNORE INTO hidden VALUES(?)", (r["question_id"],))
                execute("DELETE FROM reports WHERE question_id=?", (r["question_id"],))
                st.rerun()
            if b.button("Dismiss", key=f"dismiss_{r['id']}", width="stretch"):
                execute("DELETE FROM reports WHERE id=?", (r["id"],))
                st.rerun()
    hidden = query("SELECT question_id FROM hidden")
    if hidden and st.button(f"Restore all {len(hidden)} hidden questions"):
        execute("DELETE FROM hidden")
        st.rerun()


CLOUD_HELP = """
**Turn on permanent storage (free, about 5 minutes)**

1. Make a free Postgres database at [neon.com](https://neon.com) (no card needed): create a project and copy the
   **connection string** (it starts with `postgresql://`).
2. On Streamlit Community Cloud open your app, then **Settings → Secrets**, and paste:
   ```toml
   DATABASE_URL = "postgresql://...paste your connection string..."
   COACH_CODE = "pick-a-private-phrase"
   ```
3. Make sure your GitHub repo has a `requirements.txt` that lists `sqlalchemy` and `psycopg2-binary`, then reboot the app.

Accounts and practice history then live in that database, so they survive every restart and redeploy.
Back up first if you already have data: use the backup button below, then restore it on the sign-in page.
"""


def storage_panel():
    st.markdown("**Where your data is saved**")
    if DB_URL:
        st.success("☁️ Saved in your cloud database. Accounts and history survive restarts and redeploys.")
    elif on_temporary_disk():
        st.error("This host erases local files whenever the app restarts, so accounts are NOT safe right now.")
        st.markdown(CLOUD_HELP)
    else:
        st.info(f"Saved in the file `{DB_FILE.name}` next to the app. That is fine on your own computer.")
        with st.expander("Hosting online? Turn on permanent cloud storage"):
            st.markdown(CLOUD_HELP)
    if st.button("Prepare a backup of all accounts and history"):
        st.session_state.backup = backup_bytes()
    if st.session_state.get("backup"):
        st.download_button("⬇ Download backup", st.session_state.backup,
                           file_name=f"science_bowl_backup_{datetime.now():%Y%m%d}.db")


def coach_accounts():
    with st.form("join"):
        code = st.text_input("Team code students must enter to sign up (blank = anyone with the link)",
                             value=get_setting("join_code"))
        if st.form_submit_button("Save team code"):
            set_setting("join_code", code.strip())
            st.success("Saved.")
    show = st.toggle("Students can see the leaderboard", value=get_setting("leaderboard", "1") == "1")
    set_setting("leaderboard", "1" if show else "0")
    users = {u["id"]: u for u in all_users()}
    uid = st.selectbox("Manage account", list(users),
                       format_func=lambda i: f"{users[i]['display_name']} (@{users[i]['username']}, {users[i]['role']})")
    target, me = users[uid], ctx["user"]["id"]
    with st.form("reset", clear_on_submit=True):
        new = st.text_input("New password for this account", type="password")
        if st.form_submit_button("Reset password"):
            if password_problem(new):
                st.error(password_problem(new))
            else:
                set_password(uid, new)
                st.success("Password changed.")
    a, b = st.columns(2)
    if uid != me and a.button("Make student" if target["role"] == "coach" else "Make assistant coach", width="stretch"):
        execute("UPDATE users SET role=? WHERE id=?", ("student" if target["role"] == "coach" else "coach", uid))
        st.rerun()
    if has_old_data() and b.button("Copy old saved history into this account", width="stretch"):
        st.success(f"Copied {import_old_data(uid)} attempts.")
    if uid != me:
        sure = st.checkbox(f"I want to permanently delete {target['display_name']} and their history")
        if st.button("Delete account", disabled=not sure):
            delete_user(uid)
            st.rerun()
    st.divider()
    storage_panel()


def page_team():
    if ctx["user"]["role"] != "coach":
        st.subheader("🏅 Leaderboard")
        if get_setting("leaderboard", "1") == "1":
            leaderboard()
        else:
            st.info("Your coach has turned the leaderboard off.")
        return
    tabs = st.tabs(["Overview", "Student", "Leaderboard", "Assignments", "Reports", "Accounts", "Import questions"])
    for tab, view in zip(tabs, [coach_overview, coach_student, leaderboard, coach_assignments,
                                coach_reports, coach_accounts, import_view]):
        with tab:
            view()

# -----------------------------------------------------------------------------
# QUESTION IMPORT (coach only)
# -----------------------------------------------------------------------------
def import_view():
    local, doe = st.tabs(["📂 From your PDFs", "⬇️ From the DOE website"])
    with local:
        local_import_view()
    with doe:
        doe_import_view()


def local_import_view():
    st.write("Copy **PDF, DOCX, TXT or Markdown** files (subfolders are fine) into this folder, then extract:")
    folder = BASE / "input"
    folder.mkdir(parents=True, exist_ok=True)
    st.code(str(folder), language="text")
    files = [f for f in folder.rglob("*") if f.is_file() and f.suffix.lower() in {".pdf", ".docx", ".txt", ".md"}]
    tiles([("Files found", len(files)), ("Already extracted", count_of(PRIMARY_FILE) if PRIMARY_FILE.exists() else 0),
           ("Questions loaded", len(ctx["questions"]))])
    extractor = BASE / "extract_science_bowl.py"
    if not extractor.exists():
        st.error("`extract_science_bowl.py` is missing. Put it in the same folder as `app.py`.")
    st.caption("Keep file names and folders the same when re-importing, so saved history still matches.")
    if st.button("⚙ Extract questions", type="primary", disabled=not files or not extractor.exists()):
        ok = False
        with st.spinner(f"Extracting from {len(files):,} files…"):
            try:
                result = subprocess.run([sys.executable, str(extractor), "--input", str(folder),
                                         "--output", str(BASE / "output")], cwd=str(BASE), capture_output=True,
                                        text=True, encoding="utf-8", errors="replace", timeout=7200, check=False)
                st.session_state.import_log = (result.stdout + "\n" + result.stderr)[-24000:]
                ok = result.returncode == 0
                if not ok:
                    st.error("Extraction failed. See the log below.")
            except subprocess.TimeoutExpired:
                st.error("Extraction took over two hours. Try smaller batches.")
            except Exception as exc:
                st.error(f"Could not start the extractor: {type(exc).__name__}: {exc}")
        if ok:
            st.cache_data.clear()
            st.toast("Import finished")
            st.rerun()
    if st.session_state.get("import_log"):
        with st.expander("Last extraction log"):
            st.code(st.session_state.import_log, language="text")
    for name, label in [("file_report.csv", "Download file audit"),
                        ("questions_needing_review.csv", "Download questions needing review"),
                        ("questions.csv", "Download question bank")]:
        path = BASE / "output" / name
        if path.exists():
            st.download_button(label, path.read_bytes(), file_name=name, mime="text/csv", key=f"dl_{name}")


def doe_import_view():
    st.write("Imports every round linked from the Department of Energy's **High School Sample Questions** page. "
             "It downloads hundreds of PDFs, so it takes several minutes, and it can be re-run to resume.")
    st.link_button("Open the DOE question index ↗", DOE_PAGE)
    st.warning("Some official sample answers are outdated, and PDF parsing can misread formulas or diagrams.")
    if "doe_message" in st.session_state:
        st.success(st.session_state.pop("doe_message"))
    if st.button("⬇ Import / resume DOE rounds", type="primary"):
        bar, note = st.progress(0), st.empty()

        def update(done, total, accumulated, meta):
            bar.progress(done / total)
            note.caption(f"Processed {done}/{total} PDFs · {accumulated:,} questions")

        outcome = None
        try:
            outcome = import_doe_all(update)
        except ImportError as exc:
            st.error(f"A Python package is missing: {exc}. Run the install command at the top of app.py.")
        except Exception as exc:
            st.error(f"Import could not finish: {exc}")
        if outcome:
            st.session_state.doe_message = (f"Processed {outcome[0]} PDFs, {outcome[1]:,} questions, "
                                            f"{outcome[2]} PDFs failed.")
            st.cache_data.clear()
            st.rerun()
    for path, label in [(DOE_REPORT, "Download import audit"), (DOE_FILE, "Download DOE questions")]:
        if path.exists():
            st.download_button(label, path.read_bytes(), file_name=path.name, mime="text/csv", key=f"dl_{path.name}")

# -----------------------------------------------------------------------------
# SETTINGS
# -----------------------------------------------------------------------------
def page_settings():
    user = ctx["user"]
    prefs = user["prefs"]
    st.subheader("My defaults")
    st.caption("These load every time you sign in. A row with nothing selected means everything.")
    subjects = pick("Subjects", subjects_in_bank(), "pref_subjects", default=prefs["subjects"])
    types = pick("Question type", TYPES, "pref_types", TYPE_LABELS.get, prefs["types"])
    formats = pick("Answer format", FORMATS, "pref_formats", FORMAT_LABELS.get, prefs["formats"])
    years = pick("Years", sorted({text_field(q, "year") for q in ctx["questions"]}), "pref_years",
                 default=prefs["years"])
    a, b, c = st.columns(3)
    length = a.number_input("Questions per session", 1, 100, int(prefs["length"]))
    goal = b.number_input("Daily goal", 1, 500, int(prefs["daily_goal"]))
    rate = c.slider("Reading speed", 1.0, 9.0, float(prefs["rate"]), 0.5)
    auto = st.toggle("Grade automatically when the answer clearly matches", value=prefs["auto_grade"])
    flagged = st.toggle("Include questions flagged by the importer", value=prefs["include_flagged"])
    if st.button("💾 Save my defaults", type="primary"):
        save_prefs(user["id"], {"subjects": subjects, "types": types, "formats": formats, "years": years,
                                "length": int(length), "daily_goal": int(goal), "rate": rate,
                                "auto_grade": auto, "include_flagged": flagged})
        for key in [k for k in st.session_state if str(k).startswith("setup_")]:
            del st.session_state[key]
        st.toast("Saved")
        st.rerun()
    st.divider()
    st.subheader("Account")
    st.write(f"Signed in as **{md(user['display_name'])}** (@{md(user['username'])}, {user['role']})")
    with st.form("password", clear_on_submit=True):
        old = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password")
        if st.form_submit_button("Change password"):
            _, error = authenticate(user["username"], old)
            if error:
                st.error(error)
            elif password_problem(new):
                st.error(password_problem(new))
            else:
                set_password(user["id"], new)
                st.success("Password changed.")
    if st.button("Sign out"):
        sign_out()

# -----------------------------------------------------------------------------
# APP
# -----------------------------------------------------------------------------
def prepare_reader():
    GENERATED_FRONTEND.mkdir(parents=True, exist_ok=True)
    file = GENERATED_FRONTEND / "index.html"
    if not file.exists() or file.read_text(encoding="utf-8") != FRONTEND_HTML:
        file.write_text(FRONTEND_HTML, encoding="utf-8")
    return components.declare_component("science_bowl_player_v5", path=str(GENERATED_FRONTEND))


def main():
    st.set_page_config(page_title="Science Bowl Trainer", page_icon="🧪", layout="wide")
    if apply_theme():
        st.rerun()
    st.markdown(APP_CSS, unsafe_allow_html=True)
    try:
        init_db()
        run_app()
    except ImportError:
        if not DB_URL:
            raise
        st.error("A cloud database is set up, but `sqlalchemy` and `psycopg2-binary` are not installed. "
                 "Add both to requirements.txt and reboot the app.")
        st.stop()
    except Exception as exc:
        if type(exc).__module__.split(".")[0] not in ("psycopg2", "sqlalchemy", "sqlite3"):
            raise
        detail = (str(exc).splitlines() or [type(exc).__name__])[0].replace(DB_URL or "\0", "[DATABASE_URL]")
        st.error(f"Could not reach the database ({type(exc).__name__}). Nothing was erased, and the app will work "
                 "again as soon as it connects. If this keeps happening, check the DATABASE_URL secret.")
        st.caption(detail[:300])
        st.stop()


def run_app():
    user_id = st.session_state.get("user_id")
    user = get_user(user_id) if user_id else None
    if not user:
        # A refresh keeps the old page address, so every address must lead to sign-in.
        others = [st.Page(page_login, title="Sign in", url_path=path)
                  for path in ("practice", "review", "stats", "questions", "team", "settings")]
        st.navigation([st.Page(page_login, title="Sign in", default=True), *others], position="hidden").run()
        return
    # Streamlit forgets widget values on other pages unless they are re-saved.
    for key in [k for k in st.session_state if str(k).startswith("setup_")]:
        st.session_state[key] = st.session_state[key]
    questions = load_question_bank()
    ctx.update(user=user, questions=questions, lookup={q["_id"]: q for q in questions}, reader=prepare_reader())
    PAGES.update(
        home=st.Page(page_home, title="Home", icon=":material/home:", default=True),
        practice=st.Page(page_practice, title="Practice", icon=":material/bolt:", url_path="practice"),
        review=st.Page(page_review, title="Review", icon=":material/history:", url_path="review"),
        stats=st.Page(page_stats, title="Stats", icon=":material/monitoring:", url_path="stats"),
        bank=st.Page(page_bank, title="Questions", icon=":material/search:", url_path="questions"),
        team=st.Page(page_team, title="Team", icon=":material/groups:", url_path="team"),
        settings=st.Page(page_settings, title="Settings", icon=":material/settings:", url_path="settings"))
    current = st.navigation(list(PAGES.values()), position="top")
    if st.session_state.pop("go_home", False) and current.url_path != PAGES["home"].url_path:
        st.switch_page(PAGES["home"])
    current.run()


reset_password_from_terminal()
main()
