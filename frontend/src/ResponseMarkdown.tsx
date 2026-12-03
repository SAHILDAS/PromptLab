import highlight from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import python from 'highlight.js/lib/languages/python'
import typescript from 'highlight.js/lib/languages/typescript'
import Markdown from 'react-markdown'

for (const [name, language] of Object.entries({ bash, javascript, json, python, typescript })) {
  highlight.registerLanguage(name, language)
}

export default function ResponseMarkdown({ text }: { text: string }) {
  return <Markdown skipHtml disallowedElements={['img']} components={{
        code: ({ className, children }) => {
          const language = /^language-([\w-]+)$/.exec(className ?? '')?.[1]
          if (!language || !highlight.getLanguage(language) || typeof children !== 'string') {
            return <code className={className}>{children}</code>
          }
          // Highlight.js escapes the supplied code before applying its own span markup.
          return <code className={className} dangerouslySetInnerHTML={{ __html: highlight.highlight(children, { language }).value }} />
        },
      }}>{text}</Markdown>
}
