import { DECLINE_REASONS, declineReasonText } from './declineReasons'

describe('decline reasons', () => {
  test('match the values the backend stores', () => {
    expect(DECLINE_REASONS.map((r) => r.value)).toEqual([
      'damaged',
      'wrong_size',
      'not_as_pictured',
      'other',
    ])
  })

  test('read naturally after "Reason:"', () => {
    expect(declineReasonText('wrong_size')).toBe('wrong size')
    expect(declineReasonText('damaged')).toBe('stained or damaged')
    expect(declineReasonText('other')).toBe('something else')
    expect(declineReasonText('nonsense')).toBe('not given')
  })
})
