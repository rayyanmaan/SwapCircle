import { formatCredits, creditsPhrase, displayName } from './credits'

describe('credit wording', () => {
  test('formats whole and fractional credits', () => {
    expect(formatCredits(3)).toBe('3')
    expect(formatCredits(3.0)).toBe('3')
    expect(formatCredits(2.5)).toBe('2.5')
    expect(formatCredits(undefined)).toBe('0')
  })

  test('pluralises', () => {
    expect(creditsPhrase(1)).toBe('1 credit')
    expect(creditsPhrase(3)).toBe('3 credits')
  })

  test('prefers full name, then username, then a fallback', () => {
    expect(displayName({ full_name: 'Bob Patel', username: 'bob' })).toBe('Bob Patel')
    expect(displayName({ username: 'bob' })).toBe('bob')
    expect(displayName(null, 'the owner')).toBe('the owner')
  })
})
