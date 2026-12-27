// Runtime notices come from the exact installed versions in the lock file.
// No network fetches and no service configuration are involved.
import { readFile, readdir, writeFile } from 'node:fs/promises'
import { join, resolve, sep } from 'node:path'

const lock = JSON.parse(await readFile('package-lock.json','utf8'))
const root=resolve('node_modules')+sep
const result=['CodeBench · 第三方前端软件许可','此清单覆盖锁文件中的运行依赖。编译器、测试工具与部署组件分别管理。']
for (const [path,item] of Object.entries(lock.packages)){
  if(!path||item.dev)continue
  const base=resolve(path)
  if(!base.startsWith(root))throw new Error('软件包路径无效')
  const manifest=JSON.parse(await readFile(join(base,'package.json'),'utf8'))
  if(manifest.version!==item.version)throw new Error('锁文件与安装版本不一致 '+manifest.name)
  result.push('='.repeat(72),manifest.name+' '+item.version+' · '+item.license)
  const files=(await readdir(base,{withFileTypes:true})).filter(f=>f.isFile()&&/^(?:license|licence|copying|notice|thirdpartynotices)/i.test(f.name)).map(f=>join(base,f.name)).sort()
  if(!files.length&&['remark-math','rehype-katex'].includes(manifest.name)){
    files.push('scripts/remark-math.LICENSE')
    result.push('https://github.com/remarkjs/remark-math/blob/main/license')
  }
  if(!files.length)throw new Error('缺少运行依赖的许可声明 '+manifest.name)
  for(const file of files)result.push((await readFile(file,'utf8')).trim())
}
await writeFile('dist/THIRD_PARTY_NOTICES.txt',result.join('\n\n')+'\n')
