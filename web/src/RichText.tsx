import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'

const isImage = (s?: string) => !!s && /^\/api\/images\/[0-9a-f-]{36}$/.test(s)
export default function RichText({ text, allowImages }: { text: string; allowImages: boolean }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { trust: false, maxSize: 16, maxExpand: 500, strict: 'ignore' }]]}
        urlTransform={(url, attr) => (allowImages && attr === 'src' && isImage(url) ? url : '')}
        components={{
          a: ({ children }) => <span>{children}</span>,
          img: ({ src, alt }) =>
            allowImages && typeof src === 'string' && isImage(src) ? (
              <img loading="lazy" src={src} alt={alt || '个人插图'} />
            ) : null,
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  )
}
