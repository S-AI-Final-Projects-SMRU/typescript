// Cost: O(N) time and O(N) auxiliary space for N = input.length nucleotides.
// `input.split('')` allocates an N-element array, and `forEach` performs N
// 4-entry dictionary lookups, `undefined` checks, and string concatenations.
// Invariant: every character must be in {G, C, T, A}; otherwise throws 'Invalid input DNA.'.
export function toRna(input: string): string {
  const dictionary: { [key: string]: string } = {
    G: 'C',
    C: 'G',
    T: 'A',
    A: 'U',
  }
  let temp = ''
  input.split('').forEach((element) => {
    const current = dictionary[element]
    if (current === undefined) {
      throw new Error('Invalid input DNA.')
    }
    temp += current
  })
  return temp
}
