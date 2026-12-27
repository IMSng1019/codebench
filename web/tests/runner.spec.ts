import {test,expect,btn,signIn,enterCode,waitRun} from './fixture'

const solution=String.raw`#include <iostream>
#include <vector>
int main(){
    int n,q;
    std::cin>>n>>q;
    std::vector<long long> s(n+1);
    for(int i=1;i<=n;i++){
        std::cin>>s[i];
        s[i]+=s[i-1];
    }
    while(q--){
        int l,r;
        std::cin>>l>>r;
        std::cout<<s[r]-s[l-1]<<'\n';
    }
}
`

test.describe('自托管测试面板',()=>{
  test.skip(process.env.CB_E2E_RUNNER!=='1','需要本机隔离验收节点')

  test('断点停在真实进程，单步并恢复，记录只作观察',async({page,site})=>{
    test.setTimeout(110000)
    page.setDefaultTimeout(15000)
    await signIn(page,site)
    await page.goto(site.base+'#/work/library')
    await enterCode(page,String.raw`#include <iostream>
int main(){
    int n,q;
    std::cin>>n>>q;
    std::cerr<<"n="<<n<<'\n';
    CB_BREAK();
    std::cout<<n*q;
    CB_BREAK();
}
`)
    const panel=page.locator('.cb-runs')
    await btn(panel,'高级').click()
    await panel.getByLabel('选择测试工具').selectOption('debugger')
    await panel.getByLabel('行号',{exact:true}).fill('6')
    await btn(panel,'添加断点').click()
    await expect(btn(panel,'启动观察')).toBeEnabled()
    await btn(panel,'启动观察').click()
    await expect(panel).toContainText('已暂停 · 第 1 / 30',{timeout:40000})
    await expect(panel).toContainText('main.cpp:6')
    await expect(panel).toContainText('n=4')
    await btn(panel,'单步').click()
    await expect(panel).toContainText('已暂停 · 第 2 / 30')
    await btn(panel,'运行至结束').click()
    await expect(panel).toContainText('调试暂停 2 次')
    await expect(panel).toContainText('观察点 2')
    await expect(panel).not.toContainText('站内检测通过')
  })

  test('按文件名配对、模板验证、干净构建、版本失效和窄屏',async({page,site})=>{
    test.setTimeout(180000)
    page.setDefaultTimeout(15000)
    await signIn(page,site)
    await page.goto(site.base+'#/work/library')
    await enterCode(page,solution)
    const panel=page.locator('.cb-runs')
    const tools=panel.getByLabel('选择测试工具')
    await btn(panel,'高级').click()
    await tools.selectOption('pairs')
    const files:Record<string,string>={
      '10.in':'1 1\n10\n1 1\n','10.ans':'10\n','2.out':'-1\n',
      '2.in':'1 1\n2\n1 1\n','2.ans':'2\n',
    }
    await panel.locator('input[type=file]').setInputFiles(Object.entries(files).map(([name,body])=>({
      name,mimeType:'text/plain',buffer:Buffer.from(body),
    })))
    await expect(panel.getByLabel('2 的输出',{exact:true})).toHaveValue('2.ans')
    await btn(panel,'确认追加 2 组').click()
    const tested=await waitRun(page,btn(panel,'运行自测'))
    expect(tested.verdict).toBe('PASS')
    expect(tested.result.cases.slice(-2).map((row:{name:string})=>row.name)).toEqual(['2','10'])

    await btn(panel,'高级').click()
    await tools.selectOption('template')
    await panel.getByLabel('验证单元名称').fill('区间求和')
    await btn(panel,'保存验证单元').click()
    await btn(panel,'用当前版本验证').click()
    await expect(panel).toContainText('模板验证 · v',{timeout:60000})
    await expect(panel).toContainText('4/4 通过')
    await btn(page,'准备提交').click()
    await btn(panel,'保存并预览').click()
    await expect(panel.locator('.r-code')).toContainText('std::vector<long long>')
    const final=await waitRun(page,btn(panel,'干净构建复测'))
    expect(final.verdict).toBe('PASS')
    expect(final.result.compiled[0].cacheHit).toBe(false)
    await btn(panel,'查看最终文件').click()
    await expect(btn(panel,'复制最终文件')).toBeVisible()
    await enterCode(page,solution+'\n// 改动模板\n')
    await expect(panel).toContainText('已有其他版本')
    await tools.selectOption('template')
    await expect(panel).toContainText('需重新验证')
    await page.setViewportSize({width:390,height:844})
    await btn(page.locator('.mobile-tools'),'自测').click()
    await expect(panel).toBeVisible()
    expect(await panel.evaluate(node=>node.scrollWidth-node.clientWidth)).toBeLessThanOrEqual(1)
  })
})
