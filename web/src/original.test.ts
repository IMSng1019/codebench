import { expect, test } from 'vitest'
import { safeLink } from './ui'
import { problemInput, problemUrl } from './original'

test('题目必须匹配服务端给出的平台、题号和路径，禁止从 ID 推断被关闭的入口', () => {
  const row = { id: 'P8218', platform: 'luogu', url: 'https://www.luogu.com.cn/problem/P8218' }
  expect(problemUrl(row)).toBe(row.url)
  expect(problemUrl({ ...row, url: '' })).toBeUndefined()
  expect(problemUrl({ ...row, url: 'https://oi.wiki/basic/sort-intro/' })).toBeUndefined()
  expect(problemUrl({ ...row, id: 'P123' })).toBeUndefined()
  expect(problemUrl({ ...row, platform: 'private' })).toBeUndefined()
  expect(problemUrl({ ...row, url: row.url + '?token=remove' })).toBeUndefined()
})

test('原题输入在请求本站前丢弃参数和片段，不发送含账号的链接', () => {
  expect(problemInput('  CF 474B  ')).toBe('CF 474B')
  expect(problemInput('oj7.cn/d/math/p/X#name?sid=ignore')).toBe('oj7.cn/d/math/p/X')
  expect(problemInput('https://www.luogu.com.cn/problem/P8218?sid=ignore#part')).toBe(
    'https://www.luogu.com.cn/problem/P8218',
  )
  expect(() => problemInput('https://user:pwd@oj7.cn/p/5')).toThrow()
})

test('原题链接只接受三个站点的规范题目路径，含分域和完整后缀', () => {
  for (const url of [
    'https://www.luogu.com.cn/problem/P8218',
    'https://codeforces.com/problemset/problem/123/A2',
    'https://www.oj7.cn/p/42',
    'https://www.oj7.cn/d/team-2/p/A.2',
    'https://www.oj7.cn/d/%E6%A0%A1/p/2',
  ])
    expect(safeLink(url), url).toBe(true)
})

test('拒绝路径变形、非题目链接、额外参数、身份信息和中转站', () => {
  const root = 'https://www.luogu.com.cn/problem/'
  const valid = root + 'P8218'
  for (const url of [
    valid + '?',
    valid + '#',
    valid + '?sid=remove',
    valid + '#fragment',
    valid + '/submit',
    root + 'P0',
    root + 'P1234567890',
    root + 'CF474B',
    root + '../problem/P8218',
    valid.replace('www.', 'name@www.'),
    valid.replace('.cn/', '.cn:443/'),
    valid.replace('.cn/', '.cn.fake/'),
    valid.replace('https:', 'http:'),
    'https://codeforces.com/contest/123/problem/A2',
    'https://codeforces.com/problemset/problem/1234567890/A',
    'https://www.oj7.cn/d/foo%2Fbar/p/X',
    'https://www.oj7.cn/p/X%3Fsid',
    'https://www.oj7.cn/p/%FF',
    'https://www.oj7.cn/p/X%252Fsubmit',
    'https://www.oj7.cn/p/1/submit',
    'javascript:alert(1)',
  ])
    expect(safeLink(url), url).toBe(false)
})
