import React, {useEffect, useMemo, useRef, useState} from 'react'
import {Activity, Trophy, MessageCircle, Sparkles, Radio, Send, LogIn, UserPlus, Wifi, WifiOff} from 'lucide-react'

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
  const [aiLoading,setAiLoading]=useState(false)
  const [recommendations,setRecommendations]=useState([])
  const [recommendationSource,setRecommendationSource]=useState('')
  const [bucket,setBucket]=useState('6-10')
  const [leaderboard,setLeaderboard]=useState([])
  const [error,setError]=useState('')
  const [providerMatches,setProviderMatches]=useState([])
  const [providerError,setProviderError]=useState('')
  const [providerDetail,setProviderDetail]=useState(null)
  const [providerLoading,setProviderLoading]=useState(false)
  const lastSeqRef=useRef(0)
  const lastSeq=balls.at(-1)?.seq||0
  useEffect(()=>{lastSeqRef.current=lastSeq},[lastSeq])
  const authHeaders=token?{Authorization:`Bearer ${token}`}:{}
  const currentInnings=balls.at(-1)?.innings||1
  const inningsBalls=useMemo(()=>balls.filter(b=>b.innings===currentInnings),[balls,currentInnings])
  const score=useMemo(()=>inningsBalls.reduce((s,b)=>({runs:s.runs+b.total,wickets:s.wickets+(b.wicket?1:0),legal:s.legal+(b.legal?1:0)}),{runs:0,wickets:0,legal:0}),[inningsBalls])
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
      ws=new WebSocket(`${proto}://${location.host}/ws?matchId=demo&since=${lastSeqRef.current}`)
      ws.onopen=()=>setConnected(true)
      ws.onmessage=e=>{
        const d=JSON.parse(e.data)
        if(d.type==='ball'){
          lastSeqRef.current=Math.max(lastSeqRef.current,d.seq||0)
          setBalls(prev=>prev.some(x=>x.seq===d.seq)?prev:[...prev,d].sort((a,b)=>a.seq-b.seq))
        }
        if(d.type==='chat')setChat(prev=>prev.some(x=>x.id===d.id)?prev:[...prev,d].slice(-60))
      }
      ws.onclose=()=>{setConnected(false);if(!stopped)retry=setTimeout(connect,1200)}
      ws.onerror=()=>ws.close()
    }
    connect()
    return()=>{stopped=true;clearTimeout(retry);ws?.close()}
  },[])
  useEffect(()=>{
    if(tab!=='leaderboard')return
    const load=()=>fetch('/api/matches/demo/leaderboard').then(r=>r.json()).then(d=>setLeaderboard(d.leaderboard||[])).catch(()=>{})
    load()
    const timer=setInterval(load,10000)
    return()=>clearInterval(timer)
  },[tab])
  useEffect(()=>{fetch('/api/matches/demo/chat?limit=50').then(r=>r.json()).then(d=>setChat(d.messages||[])).catch(()=>{})},[])
  useEffect(()=>{
    if(tab!=='coach')return
    const load=()=>fetch('/api/matches/demo/recommendations').then(r=>r.json()).then(d=>{setRecommendations(d.recommendations||[]);setRecommendationSource(d.source||'')}).catch(()=>setRecommendations(['Unable to load match recommendations.']))
    load()
    const timer=setInterval(load,20000)
    return()=>clearInterval(timer)
  },[tab])

  useEffect(()=>{
    let alive=true
    const load=async()=>{
      try{
        const today=new Date().toLocaleDateString("en-CA",{timeZone:"Asia/Kolkata"})
        const r=await fetch("/api/highlightly/matches?date="+today+"&timezone=Asia%2FKolkata")
        const d=await r.json()
        if(!r.ok)throw Error(d.detail||"Unable to load Highlightly matches")
        if(alive){setProviderMatches(d.matches||[]);setProviderError("")}
      }catch(e){if(alive)setProviderError(e.message)}
    }
    load()
    const timer=setInterval(load,60000)
    return()=>{alive=false;clearInterval(timer)}
  },[])
  async function openProviderMatch(id){
    setProviderLoading(true);setProviderDetail(null)
    try{
      const r=await fetch("/api/highlightly/matches/"+id)
      const d=await r.json()
      if(!r.ok)throw Error(d.detail||"Unable to load match scorecard")
      setProviderDetail(d)
    }catch(e){setProviderError(e.message)}
    finally{setProviderLoading(false)}
  }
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
    try{
      const r=await fetch('/api/matches/demo/chat',{method:'POST',headers:{'Content-Type':'application/json',...authHeaders},body:JSON.stringify({text:message})})
      const d=await r.json();if(!r.ok)throw Error(d.detail||'Unable to send message')
      setChat(p=>p.some(x=>x.id===d.id)?p:[...p,d]);setMessage('')
    }catch(e){setError(e.message)}
  }
  async function predict(){
    try{
      const r=await fetch('/api/matches/demo/predictions',{method:'POST',headers:{'Content-Type':'application/json',...authHeaders},
        body:JSON.stringify({innings:currentInnings,over:(inningsBalls.at(-1)?.over??-1)+1,bucket})})
      const d=await r.json();if(!r.ok)throw Error(d.detail||'Prediction failed')
      setError('Prediction submitted!')
    }catch(e){setError(e.message)}
  }
  async function ask(e){
    e.preventDefault();if(!question.trim()||!token)return
    setAiLoading(true);setAnswer('')
    try{
      const r=await fetch('/api/matches/demo/ai/chat',{method:'POST',headers:{'Content-Type':'application/json',...authHeaders},body:JSON.stringify({question})})
      const d=await r.json();if(!r.ok)throw Error(d.detail||'AI chat failed')
      setAnswer(d.answer)
    }catch(err){setAnswer(err.message||'Unable to reach match assistant.')}
    finally{setAiLoading(false)}
  }
  function logout(){localStorage.removeItem('kb_token');localStorage.removeItem('kb_user');setToken('');setUser(null)}
  if(!token)return <main className="auth-wrap"><section className="auth-card"><div className="brand"><Radio/> KRIKBUZZ <span>LIVE</span></div><h1>{mode==='login'?'Welcome back':'Join the match'}</h1><p>Follow every ball. Predict the over. Back your team.</p><form onSubmit={auth}>{mode==='signup'&&<input placeholder="Your name" required value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/>}<input type="email" placeholder="Email address" required value={form.email} onChange={e=>setForm({...form,email:e.target.value})}/><input type="password" placeholder="Password (8+ characters)" required value={form.password} onChange={e=>setForm({...form,password:e.target.value})}/><button className="primary">{mode==='login'?<LogIn size={17}/>:<UserPlus size={17}/>} {mode==='login'?'Log in':'Create account'}</button></form>{error&&<p className="error">{error}</p>}<button className="link" onClick={()=>setMode(mode==='login'?'signup':'login')}>{mode==='login'?'New here? Create an account':'Already registered? Log in'}</button><small>Demo admin: admin@krikbuzz.local / Admin123!</small></section></main>
  return <div className="app"><header><div className="brand"><Radio/> KRIKBUZZ <span>LIVE</span></div><div className="head-right"><span className={connected?'online':'offline'}>{connected?<Wifi size={15}/>:<WifiOff size={15}/>} {connected?'LIVE CONNECTION':'RECONNECTING'}</span><span className="user">{user?.name}</span><button className="logout" onClick={logout}>Log out</button></div></header>
    <main className="layout"><section className="main-col"><section className="panel" style={{marginBottom:18}}><div className="panel-title"><h2>Highlightly live cricket</h2><span>Refreshes every 60 seconds</span></div>{providerError&&<p className="muted">{providerError}</p>}{!providerMatches.length&&!providerError&&<p className="muted">No fixtures returned for today, or waiting for API data…</p>}{providerMatches.map(m=><button key={m.id} className="quick-q" style={{display:"block",width:"100%",textAlign:"left",padding:"12px 0"}} onClick={()=>openProviderMatch(m.id)}><b>{m.homeTeam?.name||"Home"} vs {m.awayTeam?.name||"Away"}</b><span style={{display:"block",fontSize:13,opacity:.8}}>{m.format||"Cricket"} · {m.league?.name||"Fixture"} · {m.state?.description||"Status unavailable"}</span><span style={{display:"block",fontSize:13}}>{m.state?.teams?.home?.score||"—"} · {m.state?.teams?.away?.score||"—"} {m.state?.report||""}</span></button>)}{providerLoading&&<p className="muted">Loading scorecard…</p>}{providerDetail&&<div className="answer"><b>{providerDetail.homeTeam?.name||"Home"} vs {providerDetail.awayTeam?.name||"Away"}</b><p>{providerDetail.state?.report||providerDetail.state?.description||"Match details"}</p>{(providerDetail.statistics||[]).map((inn,i)=><p key={i}>{inn.team?.name}: <b>{inn.team?.runs}/{inn.team?.wickets}</b> ({inn.team?.overs} overs)</p>)}</div>}</section><div className="match-heading"><div><span className="eyebrow"><i/> DEMO MATCH · T20</span><h1>India <small>vs</small> Australia</h1><p>Always-live simulated match centre</p></div><span className="live-pill">● LIVE</span></div>
      <div className="score-card"><div className="score-top"><span>INDIA</span><span>{currentInnings===1?'1ST':'2ND'} INNINGS</span></div><div className="score-line"><strong>{score.runs}/{score.wickets}</strong><span>{overs} <small>OVERS</small></span></div><div className="score-bottom"><span>Run rate <b>{rr}</b></span><span>Legal balls <b>{score.legal}</b></span><span>Ball #{lastSeq}</span></div></div>
      <nav className="tabs">{[['feed','Live feed',Activity],['predict','Predict',Trophy],['chat','Fan chat',MessageCircle],['ask','AI chat',Sparkles],['coach','AI coach',Activity],['leaderboard','Leaderboard',Trophy]].map(([id,label,Icon])=><button key={id} className={tab===id?'active':''} onClick={()=>setTab(id)}><Icon size={16}/>{label}</button>)}</nav>
      {error&&<div className="notice" role="status">{error}<button onClick={()=>setError('')}>×</button></div>}
      {tab==='feed'&&<section className="panel"><div className="panel-title"><h2>Ball-by-ball</h2><span>{balls.length} deliveries stored</span></div>{balls.length===0?<p className="muted">Waiting for the first delivery…</p>:<div className="ball-list">{[...balls].reverse().slice(0,35).map(b=><article className="ball-row" key={b.seq}><div className={`ball-chip ${b.wicket?'wicket':b.total===4||b.total===6?'boundary':''}`}>{b.wicket?'W':b.total}</div><div className="ball-copy"><b>{b.over}.{b.ball||'wd'} · {b.batter}</b><p>{b.commentary}</p></div><small>#{b.seq}</small></article>)}</div>}</section>}
      {tab==='predict'&&<section className="panel"><h2><Trophy/> Predict the next over</h2><p className="muted">Choose the total runs bucket before the over begins. One prediction per fan per over.</p><div className="bucket-row">{['0-5','6-10','11+'].map(x=><button key={x} onClick={()=>setBucket(x)} className={bucket===x?'chosen':''}>{x} runs</button>)}</div><button className="primary" onClick={predict} disabled={!token}>Submit prediction</button></section>}
      {tab==='chat'&&<section className="panel"><h2><MessageCircle/> Fan chat</h2><p className="muted">Keep it friendly. Maximum 5 messages every 10 seconds.</p><div className="chat-list" aria-live="polite">{chat.map((m,i)=><p key={m.id||i}><b>{m.name||'Fan'}</b> {m.text}</p>)}</div><form className="chat-form" onSubmit={sendChat}><input value={message} onChange={e=>setMessage(e.target.value)} placeholder={token?'Share your reaction…':'Log in to chat'} disabled={!token}/><button className="primary" disabled={!token}><Send size={16}/></button></form></section>}
      {tab==='ask'&&<section className="panel"><h2><Sparkles/> AI match chat</h2><p className="muted">Ask about the score, players, run rate, wickets or match situation. Sign in to chat with the assistant.</p><form className="chat-form" onSubmit={ask}><input value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Who is leading the scoring?" disabled={!token}/><button className="primary" disabled={!token||aiLoading}><Send size={16}/></button></form>{aiLoading&&<p className="muted">Analysing live match data…</p>}{answer&&<div className="answer">{answer}</div>}</section>}
      {tab==='coach'&&<section className="panel"><h2><Activity/> AI match recommendations</h2><p className="muted">Live tactical observations based on the current innings. {recommendationSource==='gemini'?'Powered by Gemini.':'Using the built-in match analysis fallback.'}</p>{recommendations.map((tip,i)=><div className="answer" key={i}><b>{['Batting','Bowling','Match insight'][i]||'Recommendation'}</b><p>{tip}</p></div>)}</section>}
      {tab==='leaderboard'&&<section className="panel"><h2><Trophy/> Prediction leaderboard</h2>{leaderboard.length?leaderboard.map((p,i)=><div className="rank-row" key={p.name}><b>#{i+1} {p.name}</b><strong>{p.points} pts</strong></div>):<p className="muted">No predictions scored yet. Be the first to play!</p>}</section>}
    </section><aside className="side-col"><section className="panel"><h3><Activity/> Match pulse</h3><div className="stat"><span>Total runs</span><b>{score.runs}</b></div><div className="stat"><span>Wickets</span><b>{score.wickets}</b></div><div className="stat"><span>Overs</span><b>{overs}</b></div><div className="stat"><span>Run rate</span><b>{rr}</b></div></section><section className="panel"><h3><Sparkles/> Quick questions</h3>{['Who is the top scorer?','What is the current run rate?','How many wickets have fallen?'].map(q=><button className="quick-q" key={q} onClick={()=>{setQuestion(q);setTab('ask')}}>{q} →</button>)}</section><p className="side-note">Krikbuzz Live · Demo data is simulated for product testing.</p></aside></main>
  </div>
}
export default App
