/** 网页来源只允许从 API 返回的 HTTP(S) 地址打开。 */
export function sourceUrl(value: string | null) {
  if (!value) return
  try {
    const url = new URL(value)
    if (['https:', 'http:'].includes(url.protocol) && !url.username && !url.password) return url
  } catch { /* 无法解析的链接按不可用处理。 */ }
}
