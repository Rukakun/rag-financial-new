/** 公开预览只使用虚构年报数据，不读取真实历史。单位均为亿元。 */
export const samples = [
  { name: '归母净利润', value: '36.80', last: '32.00', growth: '15.00', page: 38,
    question: '2024 年归母净利润是多少？', note: '归属于母公司股东的净利润' },
  { name: '营业收入', value: '125.40', last: '114.00', growth: '10.00', page: 36,
    question: '2024 年营业收入同比增长多少？', note: '营业收入' },
  { name: '净利息收入', value: '84.00', last: '80.00', growth: '5.00', page: 37,
    question: '净利息收入比上年有何变化？', note: '净利息收入' },
]
export type Sample = typeof samples[number]
