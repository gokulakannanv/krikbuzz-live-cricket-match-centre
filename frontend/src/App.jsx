import React, {useEffect, useMemo, useRef, useState} from 'react'
import {Activity, Trophy, MessageCircle, Sparkles, Radio, Send, LogIn, UserPlus, Wifi, WifiOff} from 'lucide-react'

const API = ''
function App(){
  const [token,setToken]=useState(localStorage.getItem('kb_token')||'')
  const [user,setUser]=useState(JSON.parse(localStorage.getItem('kb_user')||'null'))
  const [mode,setMode]=useState('login')
  const [form,setForm]=useState({name:'',email:'',password:''})
  const [balls,setBalls]=useState([])
  const [connected,setConnected]=useState(false)
  const [tab,setTab]=useState('feed')
  const [chat,setChat]=useState([])
  const [message,setMessage]=useState('')
  const [question,setQuestion]=useState('')
  const [answer,setAnswer]=useState('')
  const [bucket,setBucket]=useState('6-10')
  const [leaderboard,setLeaderboard]=useState([])
  const [error,setError]=useState('')
  const wsRef=useRef(null)
  const lastSeq=balls.at(-1)?.seq||0
  const authHeaders=token?{Authorization:`Bearer ${token}`}:{}
  const score=useMemo(()=>balls.reduce((s,b)=>({runs:s.runs+b.total,wickets:s.wickets+(b.wicket?1:0),legal:s.legal+(b.legal?1:0)}),{runs:0,wickets:0,legal:0}),[balls])
  const overs=`${Math.floor(score.legal/6)}.${score.legal%6}`
  const rr=score.legal?((score.runs/(score.legal/6))).toFixed(2):'0.00'

  useEffect(()=>{
    let alive=true
    fetch('/api/matches/demo/balls?since=0').then(r=>r.json()).then(d=>{if(alive)setBalls(d.balls||[])}).catch(()=>setError('Could not load match data. Is the API running?'))
    return()=>{alive=false}
  },[])
  useEffect(()=>{
    let ws, retry, stopped=false
    const connect=()=>{
      const proto=location.protocol==='https:'?'wss':'ws'
      ws=new WebSocket(`${proto}://${location.host}/ws?matchId=demo&since=${lastSeq}`)
      wsRef.current=ws
      ws.onopen=()=>setConnected(true)
      ws.onmessage=e=>{const d=JSON.parse(e.data);if(d.type==='ball')setBalls(prev=>prev.some(x=>x.seq===d.seq)?prev:[...prev,d].sort((a,b)=>a.seq-b.seq));if(d.type==='chat')setChat(prev=>[...prev,d].slice(-60))}
      ws.onclose=()=>{setConnected(false);if(!stopped)retry=setTimeout(connect,1200)}
      ws.onerror=()=>ws.close()
    }
    connect()
    return()=>{stopped=true;clearTimeout(retry);ws?.close()}
  },[])
  useEffect(()=>{fetch('/api/matches/demo/leaderboard').then(r=>r.json()).then(d=>setLeaderboard(d.leaderboard||[])).catch(()=>{})},[tab])
  async function auth(e){
    e.preventDefault();setError('')
    try{
      const r=await fetch(`/api/auth/${mode}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(form)})
      const d=await r.json();if(!r.ok)throw Error(d.detail||'Authentication failed')
      setToken(d.token);setUser(d.user);localStorage.setItem('kb_token',d.token);localStorage.setItem('kb_user',JSON.stringify(d.user))
    }catch(err){setError(err.message)}
  }
  async function sendChat(e){
    e.preventDefault();if(!message.trim())return
    try{const r=await fetch('/api/matches/demo/chat',{method:'POST',headers:{'Content-Type':'application/json',...authHeaders},body:JSON.stringify({text:message})});const d=await r.json();if(!r.ok)throw Error(d.detail);setChat(p=>[...p,d]);setMessage('')}
    catch(e){setError(e.message)}
  }
  async function predict(){
    try{const r=await fetch('/api/matches/demo/predictions',{method:'POST',headers:{'Content-Type':'application/json',...authHeaders},body:JSON.stringify({innings:balls.at(-1)?.innings||1,over:Math.floor(score.legal/6),bucket})});const d=await r.json();if(!r.ok)throw Error(d.detail);setError('Prediction submitted!')}
    catch(e){setError(e.message)}
  }
  async function ask(e){
    e.preventDefault();try{const r=await fetch('/api/matches/demo/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question})});const d=await r.json();setAnswer(d.answer)}catch{setAnswer('Unable to reach match assistant.')}
  }
  function logout(){localStorage.clear();setToken('');setUser(null)}
  if(!token)return <main className="auth-wrap"><section className="auth-card"><div className="brand"><Radio/> KRIKBUZZ <span>LIVE</span></div><h1>{mode==='login'?'Welcome back':'Join the match'}</h1><p>Follow every ball. Predict the over. Back your team.</p><form onSubmit={auth}>{mode==='signup'&&<input placeholder="Your name" required value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/>}<input type="email" placeholder="Email address" required value={form.email} onChange={e=>setForm({...form,email:e.target.value})}/><input type="password" placeholder="Password (8+ characters)" required value={form.password} onChange={e=>setForm({...form,password:e.target.value})}/><button className="primary">{mode==='login'?<LogIn size={17}/>:<UserPlus size={17}/>} {mode==='login'?'Log in':'Create account'}</button></form>{error&&<p className="error">{error}</p>}<button className="link" onClick={()=>setMode(mode==='login'?'signup':'login')}>{mode==='login'?'New here? Create an account':'Already registered? Log in'}</button><small>Demo admin: admin@krikbuzz.local / Admin123!</small></section></main>
  return <div className="app"><header><div className="brand"><Radio/> KRIKBUZZ <span>LIVE</span></div><div className="head-right"><span className={connected?'online':'offline'}>{connected?<Wifi size={15}/>:<WifiOff size={15}/>} {connected?'LIVE CONNECTION':'RECONNECTING'}</span><span className="user">{user?.name}</span><button className="logout" onClick={logout}>Log out</button></div></header>
    <main className="layout"><section className="main-col"><div className="match-heading"><div><span className="eyebrow"><i/> DEMO MATCH · T20</span><h1>India <small>vs</small> Australia</h1><p>Always-live simulated match centre</p></div><span className="live-pill">● LIVE</span></div>
      <div className="score-card"><div className="score-top"><span>INDIA</span><span>1ST INNINGS</span></div><div className="score-line"><strong>{score.runs}/{score.wickets}</strong><span>{overs} <small>OVERS</small></span></div><div className="score-bottom"><span>Run rate <b>{rr}</b></span><span>Legal balls <b>{score.legal}</b></span><span>Ball #{lastSeq}</span></div></div>
      <nav className="tabs">{[['feed','Live feed',Activity],['predict','Predict',Trophy],['chat','Fan chat',MessageCircle],['ask','Ask the match',Sparkles],['leaderboard','Leaderboard',Trophy]].map(([id,label,Icon])=><button key={id} className={tab===id?'active':''} onClick={()=>setTab(id)}><Icon size={16}/>{label}</button>)}</nav>
      {error&&<div className="notice" role="status">{error}<button onClick={()=>setError('')}>×</button></div>}
      {tab==='feed'&&<section className="panel"><div className="panel-title"><h2>Ball-by-ball</h2><span>{balls.length} deliveries stored</span></div>{balls.length===0?<p className="muted">Waiting for the first delivery…</p>:<div className="ball-list">{[...balls].reverse().slice(0,35).map(b=><article className="ball-row" key={b.seq}><div className={`ball-chip ${b.wicket?'wicket':b.total===4||b.total===6?'boundary':''}`}>{b.wicket?'W':b.total}</div><div className="ball-copy"><b>{b.over}.{b.ball||6} · {b.batter}</b><p>{b.commentary}</p></div><small>#{b.seq}</small></article>)}</div>}</section>}
      {tab==='predict'&&<section className="panel"><h2><Trophy/> Predict the next over</h2><p className="muted">Choose the total runs bucket before the over begins. One prediction per fan per over.</p><div className="bucket-row">{['0-5','6-10','11+'].map(x=><button key={x} onClick={()=>setBucket(x)} className={bucket===x?'chosen':''}>{x} runs</button>)}</div><button className="primary" onClick={predict} disabled={!token}>Submit prediction</button></section>}
      {tab==='chat'&&<section className="panel"><h2><MessageCircle/> Fan chat</h2><p className="muted">Keep it friendly. Maximum 5 messages every 10 seconds.</p><div className="chat-list" aria-live="polite">{chat.map((m,i)=><p key={m.id||i}><b>{m.name||'Fan'}</b> {m.text}</p>)}</div><form className="chat-form" onSubmit={sendChat}><input value={message} onChange={e=>setMessage(e.target.value)} placeholder={token?'Share your reaction…':'Log in to chat'} disabled={!token}/><button className="primary" disabled={!token}><Send size={16}/></button></form></section>}
      {tab==='ask'&&<section className="panel"><h2><Sparkles/> Ask the match</h2><p className="muted">Answers are grounded in recorded demo deliveries.</p><form className="chat-form" onSubmit={ask}><input value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Who is the top scorer?"/><button className="primary"><Send size={16}/></button></form>{answer&&<div className="answer">{answer}</div>}</section>}
      {tab==='leaderboard'&&<section className="panel"><h2><Trophy/> Prediction leaderboard</h2>{leaderboard.length?leaderboard.map((p,i)=><div className="rank-row" key={p.name}><b>#{i+1} {p.name}</b><strong>{p.points} pts</strong></div>):<p className="muted">No predictions scored yet. Be the first to play!</p>}</section>}
    </section><aside className="side-col"><section className="panel"><h3><Activity/> Match pulse</h3><div className="stat"><span>Total runs</span><b>{score.runs}</b></div><div className="stat"><span>Wickets</span><b>{score.wickets}</b></div><div className="stat"><span>Overs</span><b>{overs}</b></div><div className="stat"><span>Run rate</span><b>{rr}</b></div></section><section className="panel"><h3><Sparkles/> Quick questions</h3>{['Who is the top scorer?','What is the current run rate?','How many wickets have fallen?'].map(q=><button className="quick-q" key={q} onClick={()=>{setQuestion(q);setTab('ask')}}>{q} →</button>)}</section><p className="side-note">Krikbuzz Live · Demo data is simulated for product testing.</p></aside></main>
  </div>
}
export default App
