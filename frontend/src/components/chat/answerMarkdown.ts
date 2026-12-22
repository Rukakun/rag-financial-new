import MarkdownIt from 'markdown-it'

const markdown = new MarkdownIt({ html: false, breaks: true }).disable(['link', 'image', 'autolink', 'reference'])
interface CitationEnvironment { numbers: readonly number[] }

/** 正文只生成与本轮证据对应的引用按钮。HTML、图片与链接按文本处理。 */
export function renderAnswer(text: string, numbers: readonly number[]) {
  return markdown.render(text, { numbers } satisfies CitationEnvironment)
}

markdown.renderer.rules.text = (tokens, index, _options, env: CitationEnvironment) =>
  markdown.utils.escapeHtml(tokens[index]!.content).replace(/\[(\d+)\]/g, (label: string, digits: string) => {
    const number = Number(digits)
    return env.numbers.includes(number)
      ? `<button type="button" class="inline-citation" data-citation="${number}" aria-label="查看来源 ${number}">${label}</button>`
      : label
  })
