const phone = /(?<![\d\w])(?:\+?86[ -]?)?1[3-9]\d[ -]?\d{4}[ -]?\d{4}(?!\d)/g
const wechat = /(?:微信(?:号)?|wechat|weixin|wx)\s*(?:是|为|[:：])?\s*[A-Za-z][\w-]{5,19}(?![\w-])/gi

export function redactContacts(text: string): string {
  return text.normalize('NFKC').trim()
    .replace(wechat, '微信[已隐藏]')
    .replace(phone, '[手机号已隐藏]')
}
