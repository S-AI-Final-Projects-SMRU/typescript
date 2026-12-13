export function encode(plaintext: string): string {
  if (plaintext.length === 0) {
    return ''
  }

  const out: string[] = []
  let runChar = plaintext[0]
  let runCount = 1

  for (let i = 1; i < plaintext.length; i++) {
    const ch = plaintext[i]
    if (ch === runChar) {
      runCount++
    } else {
      out.push(runCount > 1 ? `${runCount}${runChar}` : runChar)
      runChar = ch
      runCount = 1
    }
  }

  out.push(runCount > 1 ? `${runCount}${runChar}` : runChar)
  return out.join('')
}

export function decode(cypher: string): string {
  const out: string[] = []
  let countDigits = ''

  for (let i = 0; i < cypher.length; i++) {
    const ch = cypher[i]
    if (ch >= '0' && ch <= '9') {
      countDigits += ch
    } else {
      const repeats = countDigits.length > 0 ? Number(countDigits) : 1
      out.push(ch.repeat(repeats))
      countDigits = ''
    }
  }

  return out.join('')
}
