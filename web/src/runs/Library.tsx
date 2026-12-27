import {ArchiveRestore, ArrowUpRight, Check, ClipboardList, Play, Printer, Trash2} from 'lucide-react'
import {useEffect, useState} from 'react'
import {api, post} from '../api'
import {message, publicCase} from './logic'
import {Block, Status} from './shared'
import type {ReportError, Start} from './shared'
import type {Counterexample, Regression, RunPanelProps, Suite, TestCase} from './types'

interface Props{
  props: RunPanelProps
  append:(cases:TestCase[])=>void
  blocked:boolean
  submit:Start
  show:(id:string)=>void
  report:ReportError
}

function Archive({record,report}:{record:Regression,report:ReportError}){
  const [history,receive]=useState<(Counterexample & {original:string,version:number})>()
  return <details onToggle={e=>{
    if(e.currentTarget.open&&!history)void api<{archive:Counterexample & {original:string,version:number}}>('/runs/regressions/'+record.id+'/archive')
      .then(data=>receive(data.archive)).catch(e=>report(message(e)))
  }}>
    <summary>导入的运行档案 · 只读，未在当前站点复验</summary>
    {history&&<>
      <p className="r-muted">版本 {history.version} · {history.seed==null?'未记录种子':'种子 '+history.seed}</p>
      {history.original!==record.input&&<Block title="缩减前原始输入" value={history.original}/>}
      <div className="r-grid"><Block title="原快解输出" value={history.fast.stdout}/><Block title="原慢解输出" value={history.slow.stdout}/></div>
      {history.fast.stderr&&<Block title="原快解诊断" value={history.fast.stderr}/>}
      {history.slow.stderr&&<Block title="原慢解诊断" value={history.slow.stderr}/>}
    </>}
  </details>
}

export function Regressions({props,append,blocked,submit,show,report}:Props){
  const [rows,setRows]=useState<Regression[]>()
  useEffect(()=>{
    let current=true
    void api<{regressions:Regression[]}>('/runs/regressions?problem='+encodeURIComponent(props.problemId)).then(data=>{
      if(current)setRows(data.regressions)
    }).catch(e=>{if(current)report(message(e))})
    return()=>{current=false}
  },[props.problemId])
  const cases=(rows??[]).map(publicCase)
  return <div className="r-stack">
    <div className="r-row">
      <strong>本题反例 · {cases.length} 组</strong>
      <div className="r-actions">
        <button disabled={blocked||!cases.length} onClick={()=>submit({mode:'cases',cases})}><Play size={13}/>整组重放</button>
        <button disabled={!cases.length} onClick={()=>append(cases)}>全部加入自测</button>
      </div>
    </div>
    {rows?.length===0&&<p className="r-muted">在对拍差异中核对原始输入与慢解，再保存一组反例。</p>}
    {rows?.map(row=><details key={row.id}>
      <summary>{row.name} · {row.provenance.seed!=null?'种子 '+row.provenance.seed+' · ':''}{row.repaired?'已验证修复':'待重放'}</summary>
      <div className="r-grid">
        <Block title="原始输入" value={row.input}/>
        <Block title="核对后的预期" value={row.expected??''}/>
      </div>
      {row.notes&&<p>{row.notes}</p>}
      {row.archived&&!row.source&&<Archive record={row} report={report}/>}
      <div className="r-actions">
        {row.source&&<>
          <button onClick={()=>show(row.source!)}>原始证据<ArrowUpRight size={13}/></button>
          <button disabled={blocked} onClick={()=>submit({mode:'replay',source:row.source!})}><ArchiveRestore size={13}/>新旧版重放</button>
        </>}
        {row.repaired&&<button onClick={()=>show(row.repaired!)}><Check size={13}/>验证记录</button>}
        <button onClick={()=>append([publicCase(row)])}>加入自测</button>
      </div>
    </details>)}
  </div>
}

export function Templates({props,blocked,submit,show,report,append}:Props){
  const [suites,setSuites]=useState<Suite[]>()
  const [name,setName]=useState('')
  const [working,setWorking]=useState(false)
  const [revision,setRevision]=useState(0)
  const [all,setAll]=useState(false)
  const [fromSamples,setFromSamples]=useState(props.cases.length===0)
  const cases=fromSamples?props.samples:props.cases
  useEffect(()=>{
    let current=true
    void api<{templates:Suite[]}>('/runs/templates'+(all?'':'?problem='+encodeURIComponent(props.problemId))).then(data=>{
      if(current)setSuites(data.templates)
    }).catch(e=>{if(current)report(message(e))})
    return()=>{current=false}
  },[props.problemId,revision,all])
  async function save(previous?:Suite){
    if(previous&&!window.confirm('用当前主解、依赖和所选用例更新这个单元？更新后需要重新验证。'))return
    setWorking(true)
    try{
      const snapshot=await props.save()
      await post('/runs/templates',{snapshot,name:previous?.name??name,cases,id:previous?.id})
      setName('');setRevision(n=>n+1)
    }catch(e){report(message(e))}
    finally{setWorking(false)}
  }
  async function remove(suite:Suite){
    if(!window.confirm('移除「'+suite.name+'」的模板验证单元？工作区原文件与历史运行记录会保留。'))return
    try{await post('/runs/templates/'+suite.id+'/delete',{});setRevision(n=>n+1)}
    catch(e){report(message(e))}
  }
  const canSave=cases.length>0&&cases.every(c=>c.expected!=null)&&!working
  return <div className="r-stack">
    <div className="r-row">
      <strong>个人模板测试</strong>
      <label><input type="checkbox" checked={all} onChange={e=>setAll(e.target.checked)}/>全部题目</label>
      <button disabled={!suites?.length} onClick={()=>window.print()}><Printer size={14}/>打印赛前清单</button>
    </div>
    <p className="r-muted">在工作区写好模板、依赖与例题入口，选择一组有预期输出的测试。修改依赖或切换运行环境后需重新验证。</p>
    <div className="r-actions">
      <input aria-label="验证单元名称" placeholder="如：并查集边界测试" maxLength={50} value={name} onChange={e=>setName(e.target.value)}/>
      <select aria-label="模板用例" value={fromSamples?'samples':'custom'} onChange={e=>setFromSamples(e.target.value==='samples')}>
        <option value="custom">自测 {props.cases.length} 组</option>
        <option value="samples">样例 {props.samples.length} 组</option>
      </select>
      <button disabled={!canSave||!name.trim()} onClick={()=>save()}><ClipboardList size={14}/>保存验证单元</button>
    </div>
    <div className="r-print">
      <h3>CodeBench · 赛前模板检查表</h3>
      <p>请核对本场规则是否允许使用资料。逐项检查语言标准、下标、复杂度、输入边界和依赖。</p>
      <table><thead><tr><th>检查</th><th>名称 / 来源</th><th>依赖与用例数</th><th>环境 / 状态</th></tr></thead>
        <tbody>{suites?.map(row=><tr key={row.id}>
          <td>□</td><td>{row.name} · {row.problem}</td><td>{row.example.sources.join('、')} · {row.cases.length} 组</td>
          <td>{row.example.language} {row.version} <Status verdict={row.status}/></td>
        </tr>)}</tbody></table>
    </div>
    {suites?.map(row=><article key={row.id} className="r-suite">
      <div className="r-row">
        <strong>{row.name} · {row.problem}</strong>
        <Status verdict={row.status}/>
        <span className="r-muted">{row.cases.length} 组 · {row.example.language} {row.version}</span>
      </div>
      <div className="r-actions">
        {props.problemId===row.problem&&<>
          <button disabled={blocked} onClick={()=>submit({mode:'template'},undefined,'/runs/templates/'+row.id+'/verify')}>
            <Play size={13}/>用当前版本验证
          </button>
          <button disabled={!canSave} onClick={()=>save(row)}>更新单元</button>
        </>}
        {row.latest&&<button onClick={()=>show(row.latest!)}>上次结果</button>}
        <button onClick={()=>append(row.cases)}>复制用例</button>
        <button onClick={()=>remove(row)}><Trash2 size={13}/>移除</button>
      </div>
      {row.example.sources.map(file=><details key={file}>
        <summary>{file}</summary>
        <Block title="保存时的内容" value={row.example.files[file]}/>
        <button onClick={()=>props.onAddFile(file,row.example.files[file])}>添加到当前工作区</button>
      </details>)}
      {row.archive&&<details>
        <summary>导入的验证摘要 · 请在本站重新验证</summary>
        <p>{row.archive.created} · 版本 {row.archive.version} · {row.archive.verdict}</p>
        {row.archive.cases.map((item,i)=><div key={i}>{item.name} · {item.verdict}</div>)}
      </details>}
    </article>)}
  </div>
}
