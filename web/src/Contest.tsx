import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, CalendarClock, Check, ClipboardCheck, Clock3, FileText, Flag, History, ListChecks, Play, Printer, RotateCcw, Trophy } from 'lucide-react'
import { post } from './api'
import { Badge,Banner,dateTime,Empty,fail,flash,go,Heading,Load,period,Query,study,Toggle,useData,work } from './ui'
import { useSite } from './site'
import type { Bank,Contest,ProblemMeta,Rules } from './types'
import './contest.css'

type Listing={active:Contest|null;history:Contest[];verdicts:string[]}
const modes={closed:'单机模拟',mock:'自定规则模拟',formal:'正式比赛'}
const boardFields:Record<string,string>={reader:'读题人',implementer:'实现者',reviewer:'检查者',queue:'上机顺序',confirmed:'已经确定',risk:'最大风险',todo:'上机前还差什么',hypothesis:'当前猜想',counterexample:'最小失败输入',excluded:'已排除原因',next:'下一步准备查什么',inputs:'输入对象与组数',outputs:'输出的精确定义',bounds:'边界、单位和规模',brute:'最小规模暴力',bottleneck:'重复计算与瓶颈'}
const checklist=['核对题号、语言标准和主程序版本','在干净环境重编最终文件','回放样例、边界、大数与历史反例','清除日志、重定向、测试程序和私有材料','检查精度、格式、无解与交互刷新','在原站自行提交，核对回执并记录版本']
const events:Record<string,string>={focus:'切题',read:'读题',queue:'上机',handoff:'交接',check:'核对',verdict:'手记结果',note:'备注',break:'暂停思考',end:'结束'}

function PickProblems({items,selected,change}:{items:ProblemMeta[];selected:string[];change:(v:string[])=>void}){
  const [q,type]=useState('')
  return <section className="stack">
    <div className="between wrap"><strong>题目与顺序 · {selected.length} / 26</strong>
      <Query value={q} onChange={type} placeholder="搜索题目或编号"/></div>
    {selected.length>0&&<div className="row wrap">{selected.map((id,i)=><button key={id} className="small selected" onClick={()=>change(selected.filter(k=>k!==id))}>{String.fromCharCode(65+i)} · {items.find(t=>t.id===id)?.title} ×</button>)}</div>}
    <div className="problem-picker">{items.filter(t=>[t.title,t.id].join(' ').toLowerCase().includes(q.toLowerCase())).map(t=>
      <button key={t.id} aria-pressed={selected.includes(t.id)} onClick={()=>change(selected.includes(t.id)?selected.filter(k=>k!==t.id):[...selected,t.id])}
        disabled={selected.length>=26&&!selected.includes(t.id)}>{t.title}{t.platform!=='local'&&<small>{t.id}</small>}{selected.includes(t.id)&&<Check/>}</button>)}</div>
  </section>
}

function Create({list}:{list:Listing}){
  const {data,error}=useData<Bank>('/problems')
  const [mode,change]=useState<Contest['mode']>('closed')
  const [name,set]=useState('个人限时训练')
  const [minutes,time]=useState(90)
  const [rules,adjust]=useState<Rules>({selfTest:true,templates:false,import:false,debug:false,external:false,penalty:20,counted:['WA','RE','MLE','TLE','OLE']})
  const [selected,pick]=useState<string[]>([])
  const [busy,lock]=useState(false)
  const start=async(retry?:number)=>{
    lock(true)
    try{
      const row=await post<Contest>('/contests/start',retry?{retry}:{mode,name,minutes,rules,problems:selected})
      window.dispatchEvent(new Event('cb:activity'));go('contest',row.id)
    }catch(e){fail(e)}finally{lock(false)}
  }
  if(!data)return <Load error={error}/>
  const bank=[...data.local.filter(p=>p.kind==='code'),...data.private.filter(p=>p.platform!=='lab'),...data.external.filter(p=>!data.private.some(t=>t.id===p.id))]
  return <>
    <Heading title="限时训练" sub="给一组题分配机时，练习读题、换题和最后检查。"><button onClick={()=>study('icpc-1')}><Trophy/>第一次打 ICPC</button></Heading>
    <div className="split-page"><div className="card stack">
      <div className="segments">{Object.entries(modes).map(([value,label])=><button key={value} className={value===mode?'active':''} onClick={()=>{change(value as Contest['mode']);adjust({...rules,selfTest:value!=='formal'})}}>{label}</button>)}</div>
      <div className="form-grid"><label>比赛名<input value={name} maxLength={120} onChange={e=>set(e.target.value)}/></label>
        <label>比赛时长（分钟）<input type="number" value={minutes} min="1" max="1440" onChange={e=>time(+e.target.value)}/></label></div>
      <Banner>{mode==='formal'?'以本场规则为准，关闭 AI 不代表允许在比赛中使用本站。':'模拟期间将隐藏 AI、知识点、旧稿和提示。网站无法限制你在本机使用的其他程序。'}</Banner>
      <div className="row wrap">
        <Toggle label="允许站内自测" value={rules.selfTest} onChange={v=>adjust({...rules,selfTest:v})}/>
        {([['templates','模板'],['debug','调试'],['import','文件导入'],['external','原题链接']] as const).map(([key,title])=>
          <Toggle key={key} label={title} disabled={mode==='closed'} value={mode!=='closed'&&rules[key]} onChange={v=>adjust({...rules,[key]:v})}/>)}
      </div>
      <details><summary>计分规则 · 每次错误加 {rules.penalty} 分钟</summary>
        <div className="stack"><label>每次计罚分钟数<input value={rules.penalty} type="number" min="0" max="180" onChange={e=>adjust({...rules,penalty:+e.target.value})}/></label>
          <div className="row wrap">{list.verdicts.filter(v=>v!=='AC').map(v=><Toggle key={v} label={v} value={rules.counted.includes(v)} onChange={on=>adjust({...rules,counted:on?[...rules.counted,v]:rules.counted.filter(k=>k!==v)})}/>)}</div>
          <small>仅对最终解出的题累计首次 AC 前的错误。站内测试不计罚时。</small></div>
      </details>
      <PickProblems items={bank} selected={selected} change={pick}/>
      <button className="primary large" onClick={()=>start()} disabled={!name.trim()||!selected.length||busy}><Play/>开始计时</button>
    </div>
    <aside className="stack">
      <div className="card stack"><h2>第一次模拟</h2><p className="muted">挑两道能上手的题和一道挑战题，预留最后十分钟核对版本。限时练习只记录本人手填结果。</p>
        <button onClick={()=>study('icpc-2')}>三人共用一台电脑怎么安排</button><button onClick={()=>study('icpc-8')}>提交前检查</button></div>
      <div className="card stack"><h2>历史比赛</h2>{!list.history.length&&<p className="muted">结束比赛后可查看时间轴和重练。</p>}
        {list.history.map(row=><div key={row.id} className="stack tight divide"><strong>{row.name}</strong><span className="muted small">{dateTime(row.created)} · {row.minutes} 分钟</span>
          <div className="row"><button onClick={()=>go('contest',row.id)}>复盘</button><button disabled={busy} onClick={()=>start(row.id)}><RotateCcw/>重练</button></div></div>)}</div>
    </aside></div>
  </>
}

function Handoff({race,refId,update}:{race:Contest;refId:string;update:(data:object)=>Promise<void>}){
  const current=race.board[refId]||{}
  const [fields,edit]=useState(current)
  const [dirty,touch]=useState(false)
  const check=(fields.checklist||[]) as boolean[]
  const change=(key:string,value:string|boolean[])=>{edit({...fields,[key]:value});touch(true)}
  const save=()=>update({action:'board',fields}).then(()=>touch(false))
  return <div className="stack">
    <div className="form-grid">{Object.entries(boardFields).map(([k,label])=>
      <label key={k}>{label}<input maxLength={2000} disabled={!!race.finished} value={String(fields[k]||'')} onChange={e=>change(k,e.target.value)}/></label>)}</div>
    <section className="stack tight"><h3>提交前核对</h3>
      {checklist.map((label,i)=><Toggle key={i} label={label} value={!!check[i]} disabled={!!race.finished}
        onChange={v=>change('checklist',checklist.map((_,j)=>j===i?v:!!check[j]))}/>)}
    </section>
    {!race.finished&&<button className="primary" disabled={!dirty} onClick={()=>save().catch(fail)}>保存分工与检查表</button>}
  </div>
}

function RaceView({data}:{data:Contest}){
  const [race,refresh]=useState(data),[ref,select]=useState(data.focus)
  const [detail,set]=useState(''),[review,edit]=useState(data.review)
  const [op,action]=useState('read'),[verdict,mark]=useState('WA'),[minute,stamp]=useState('')
  const [now,tick]=useState(Date.now()),[base]=useState(Date.parse(data.server)-Date.now())
  const closed=!!race.finished,minutes=Math.floor(Math.max(0,now+base-Date.parse(race.created))/60000)
  const [tab,change]=useState('log')
  const {reload}=useSite()
  const update=async(fields:object)=>{
    const latest=await post<Contest>('/contests/'+race.id,{ref,...fields})
    refresh(latest)
    if(latest.finished){window.dispatchEvent(new Event('cb:activity'));reload()}
  }
  useEffect(()=>{
    if(closed)return
    const timer=window.setInterval(()=>tick(Date.now()),1000)
    return ()=>clearInterval(timer)
  },[closed])
  useEffect(()=>{if(!closed&&minutes>=race.minutes)location.reload()},[minutes,race.minutes,closed])
  const add=async()=>{
    await update({action:op,detail:op==='verdict'?verdict:detail,minute:minute?+minute:undefined})
    set('');stamp('')
  }
  const end=async()=>{
    if(!confirm('确认结束比赛？计时记录会保留，之后可以重练。'))return
    await update({action:'end'})
  }
  return <>
    <Heading title={race.name} sub={modes[race.mode]+' · '+race.minutes+' 分钟 · 计罚 '+race.rules.penalty+' 分钟 / 次'}>
      <button onClick={()=>window.print()}><Printer/>打印分工表</button>
      {closed?<button onClick={()=>go('contest')}>全部比赛</button>:<button className="negative" onClick={()=>end().catch(fail)}><Flag/>结束比赛</button>}
    </Heading>
    <div className="race-overview card">
      <div><small>{closed?'实际用时':'剩余时间'}</small><strong>{period(closed?race.elapsed*60:(Date.parse(race.ends)-now-base)/1000)}</strong></div>
      <div><small>手记通过</small><strong>{race.score.solved} / {race.problems.length}</strong></div>
      <div><small>总罚时</small><strong>{race.score.penalty} 分钟</strong></div>
      <div><small>本站 AI</small><strong>{closed?'已结束':'已停用'}</strong></div>
    </div>
    <div className="race-body">
      <aside className="stack">
        <section className="card stack"><h2>题组与机时</h2>{race.score.rows.map((row,i)=>
          <button key={row.ref} className="race-item" aria-pressed={row.ref===ref} onClick={()=>select(row.ref)}>
            <b>{String.fromCharCode(65+i)}</b><span className="grow truncate">{race.names[row.ref]}</span>
            {row.solved?<Badge tone="ok">+{row.penalty}</Badge>:row.misses?<Badge tone="warn">−{row.misses}</Badge>:null}
          </button>)}
          {!closed?<button className="primary" onClick={()=>work(ref)}>进入所选题目 <ArrowRight/></button>:
            <><button onClick={()=>update({action:'plan'}).then(()=>flash('已安排隔日补题')).catch(fail)}>加入明日补题</button>
            <button onClick={()=>work(ref)}>开始练习与讲题</button></>}
        </section>
        {closed?<section className="card stack"><h2>赛后总结</h2>
          <textarea rows={6} value={review} onChange={e=>edit(e.target.value)} placeholder="本来能拿却丢了、差一个观察、需要新知识。写下第一次卡点和下次的具体动作。"/>
          <button onClick={()=>update({action:'review',review}).then(()=>flash('已保存赛后总结')).catch(fail)}>保存复盘</button>
          <button onClick={()=>post<Contest>('/contests/start',{retry:race.id}).then(r=>{window.dispatchEvent(new Event('cb:activity'));go('contest',r.id)}).catch(fail)}><RotateCcw/>限时重练</button>
        </section>:<p className="muted small">自测不算提交。请在赛事允许范围内使用本站，手动登记结果和时间。</p>}
      </aside>
      <div className="card stack">
        <div className="bar-tabs"><button className={tab==='log'?'active':''} onClick={()=>change('log')}><History/>时间轴</button>
          <button className={tab==='desk'?'active':''} onClick={()=>change('desk')}><ListChecks/>读题、分工与交接</button></div>
        {tab==='desk'?<><h3>{race.names[ref]}</h3><Handoff key={ref} race={race} refId={ref} update={update}/></>:<>
          {!closed&&<div className="stack">
            <div className="row wrap"><strong>{race.names[ref]}</strong><select aria-label="事件类型" value={op} onChange={e=>action(e.target.value)}>
              {Object.entries(events).filter(([k])=>!['end','focus'].includes(k)).map(([k,t])=><option key={k} value={k}>{t}</option>)}</select>
              {op==='verdict'?<>
                <select aria-label="手记结果" value={verdict} onChange={e=>mark(e.target.value)}>{['AC','WA','TLE','RE','CE','MLE','OLE'].map(k=><option key={k}>{k}</option>)}</select>
                <input aria-label="第几分钟提交" type="number" min="0" max={minutes} placeholder={'第 '+minutes+' 分钟'} value={minute} onChange={e=>stamp(e.target.value)}/></>:
                <input className="grow" placeholder="决策、换题理由或当前进展" value={detail} onChange={e=>set(e.target.value)}/>}
              <button className="primary" onClick={()=>add().catch(fail)}>添加记录</button>
            </div>
          </div>}
          <div className="race-events">{race.events.slice().reverse().map(event=><div key={event.id} className="row">
            <strong className="mono">{event.minute}′</strong><Badge>{events[event.kind]}</Badge>
            <span>{race.names[event.ref]}</span><span className="muted">{event.detail}</span>
          </div>)}</div>
        </>}
      </div>
    </div>
  </>
}

export function ContestPage({id}:{id?:string}){
  const list=useData<Listing>(!id?'/contests':null)
  const detail=useData<Contest>(id?'/contests/'+encodeURIComponent(id):null)
  if(id)return detail.data?<RaceView data={detail.data}/>:<Load error={detail.error}/>
  return list.data?list.data.active?<RaceView data={list.data.active}/>:<Create list={list.data}/>:<Load error={list.error}/>
}
