import {
  agreePickupByText,
  countdownText,
  daysLeft,
  expiredText,
  formatPickupDate,
  needsPickupAgreed,
  parseServerTime,
} from './pickupDeadline'

describe('pickup deadline wording', () => {
  test('formats the date as "Thu 14 Jan"', () => {
    expect(formatPickupDate('2027-01-14T14:00:00.000000')).toBe('Thu 14 Jan')
    expect(agreePickupByText('2027-01-14T14:00:00.000000')).toBe('Agree a pickup by Thu 14 Jan')
  })

  test('reads server times with microseconds', () => {
    const date = parseServerTime('2027-01-14T14:05:06.123456')
    expect(date.getHours()).toBe(14)
    expect(date.getMinutes()).toBe(5)
    expect(date.getMilliseconds()).toBe(123)
    expect(parseServerTime(null)).toBeNull()
    expect(parseServerTime('not a date')).toBeNull()
  })

  test('counts whole days left, rounding up', () => {
    const now = new Date(2027, 0, 11, 14, 0)
    expect(daysLeft('2027-01-14T14:00:00', now)).toBe(3)
    expect(daysLeft('2027-01-14T13:00:00', now)).toBe(3)
    expect(daysLeft('2027-01-12T14:00:01', now)).toBe(2)
    expect(daysLeft('2027-01-11T15:00:00', now)).toBe(1)
    expect(daysLeft('2027-01-11T13:00:00', now)).toBe(0)
  })

  test('says "1 day left" once under 24 hours are left', () => {
    const now = new Date(2027, 0, 11, 14, 0)
    expect(countdownText('2027-01-12T09:00:00', now)).toBe('1 day left to agree a pickup')
    expect(countdownText('2027-01-14T14:00:00', now)).toBe('3 days left to agree a pickup')
    expect(countdownText('2027-01-11T13:00:00', now)).toBeNull()
  })

  test('only approved swaps without an agreed pickup need one agreed', () => {
    const pickup_by = '2027-01-14T14:00:00'
    expect(needsPickupAgreed({ status: 'approved', pickup_by })).toBe(true)
    expect(needsPickupAgreed({ status: 'approved', pickup_by, pickup_time: '2027-01-13T14:00:00' })).toBe(false)
    expect(needsPickupAgreed({ status: 'pending', pickup_by })).toBe(false)
    expect(needsPickupAgreed({ status: 'approved' })).toBe(false)
  })

  test('says how an expired swap ended for each person', () => {
    expect(expiredText({ credits_required: 3 }, false)).toBe(
      'This swap expired because no pickup was agreed. Your 3 credits are back.'
    )
    expect(expiredText({ credits_required: 1 }, false)).toBe(
      'This swap expired because no pickup was agreed. Your 1 credit is back.'
    )
    expect(expiredText({ credits_required: 3 }, true)).toBe(
      'This swap expired because no pickup was agreed. Your item is listed again.'
    )
  })
})

describe('pickup time wording', () => {
  const { formatPickupTime, pickupLine, pickupAgreedText } = require('./pickupDeadline')

  test('reads "Thu 14 Jan, 2:00 PM"', () => {
    expect(formatPickupTime('2027-01-14T14:00:00.000000')).toBe('Thu 14 Jan, 2:00 PM')
    expect(formatPickupTime('2027-01-14T00:05:00')).toBe('Thu 14 Jan, 12:05 AM')
    expect(formatPickupTime('2027-01-14T12:30:00')).toBe('Thu 14 Jan, 12:30 PM')
    expect(pickupLine('2027-01-14T14:00:00', 'Library entrance')).toBe(
      'Thu 14 Jan, 2:00 PM, Library entrance'
    )
  })

  test('says the agreed pickup once there is one', () => {
    expect(
      pickupAgreedText({ pickup_time: '2027-01-14T14:00:00', pickup_spot: 'Library entrance' })
    ).toBe('Pickup agreed: Thu 14 Jan, 2:00 PM, Library entrance')
    expect(pickupAgreedText({})).toBeNull()
  })
})
