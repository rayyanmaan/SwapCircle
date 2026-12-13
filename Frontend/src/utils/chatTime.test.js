import { formatChatTime } from './chatTime'

describe('formatChatTime', () => {
  const now = new Date(2026, 11, 12, 15, 30)

  test('shows the time for today', () => {
    expect(formatChatTime(new Date(2026, 11, 12, 9, 5).toISOString(), now)).toBe('09:05')
  })

  test('shows Yesterday for yesterday', () => {
    expect(formatChatTime(new Date(2026, 11, 11, 22, 0).toISOString(), now)).toBe('Yesterday')
  })

  test('shows the day and month this year, and the year otherwise', () => {
    expect(formatChatTime(new Date(2026, 10, 3).toISOString(), now)).toBe('3 Nov')
    expect(formatChatTime(new Date(2025, 10, 3).toISOString(), now)).toBe('3 Nov 2025')
  })

  test('is empty for missing or bad values', () => {
    expect(formatChatTime(null, now)).toBe('')
    expect(formatChatTime('nonsense', now)).toBe('')
  })
})
