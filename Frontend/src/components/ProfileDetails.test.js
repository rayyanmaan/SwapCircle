import { render, screen, within } from '@testing-library/react'
import { renderHook, waitFor } from '@testing-library/react'
import ProfileDetails, { joinedMonth } from './ProfileDetails'

jest.mock('@/services/api', () => ({
  userAPI: { getUser: jest.fn(), getUserByUsername: jest.fn() },
  itemsAPI: { getItems: jest.fn(), getSwapHistory: jest.fn() },
}))

const details = () => screen.getByRole('list', { name: 'Member details' })

describe('ProfileDetails', () => {
  test('shows all four details together, in order', () => {
    render(
      <ProfileDetails emailVerified joinedAt="2027-01-15T09:30:00+00:00" completedSwaps={0} itemsListed={5} />
    )
    const items = within(details()).getAllByRole('listitem').map((li) => li.textContent)
    expect(items).toEqual(['Email verified', 'Joined Jan 2027', 'New member', '5 items listed'])
  })

  test('"Email verified" only when the email is verified', () => {
    const { rerender } = render(<ProfileDetails emailVerified completedSwaps={0} itemsListed={0} />)
    expect(screen.getByTestId('profile-email-verified')).toHaveTextContent('Email verified')
    rerender(<ProfileDetails emailVerified={false} completedSwaps={0} itemsListed={0} />)
    expect(screen.queryByTestId('profile-email-verified')).not.toBeInTheDocument()
    rerender(<ProfileDetails completedSwaps={0} itemsListed={0} />)
    expect(screen.queryByTestId('profile-email-verified')).not.toBeInTheDocument()
  })

  test('never says anything about student status or a verified campus', () => {
    render(<ProfileDetails emailVerified joinedAt="2026-12-01" completedSwaps={3} itemsListed={2} />)
    const text = details().textContent.toLowerCase()
    expect(text).not.toMatch(/student|campus|university|school/)
    expect(text.match(/verified/g)).toHaveLength(1)
    expect(text).toContain('email verified')
  })

  test('the join month is read from the date as written', () => {
    render(<ProfileDetails joinedAt="2026-12-31T23:30:00-05:00" completedSwaps={0} itemsListed={0} />)
    expect(screen.getByTestId('profile-joined')).toHaveTextContent('Joined Dec 2026')
  })

  test.each([null, undefined, '', 'not a date'])('no join date when it is %p, and no error', (joinedAt) => {
    render(<ProfileDetails joinedAt={joinedAt} completedSwaps={0} itemsListed={0} />)
    expect(screen.queryByTestId('profile-joined')).not.toBeInTheDocument()
    expect(details()).toHaveTextContent('New member')
  })

  test.each([0, undefined, null])('"New member" with %p completed swaps, in the completed-swaps place', (n) => {
    render(<ProfileDetails completedSwaps={n} itemsListed={0} />)
    expect(screen.getByTestId('profile-new-member')).toHaveTextContent('New member')
    expect(screen.queryByTestId('profile-completed-swaps')).not.toBeInTheDocument()
  })

  test('goes away after the first completed swap', () => {
    const { rerender } = render(<ProfileDetails completedSwaps={0} itemsListed={0} />)
    rerender(<ProfileDetails completedSwaps={1} itemsListed={0} />)
    expect(screen.queryByTestId('profile-new-member')).not.toBeInTheDocument()
    expect(screen.getByTestId('profile-completed-swaps').textContent).toBe('1 completed swap')
    rerender(<ProfileDetails completedSwaps={12} itemsListed={0} />)
    expect(screen.getByTestId('profile-completed-swaps')).toHaveTextContent('12 completed swaps')
  })

  test.each([
    [5, '5 items listed'],
    [1, '1 item listed'],
    [0, '0 items listed'],
    [undefined, '0 items listed'],
  ])('%p items reads "%s"', (n, text) => {
    render(<ProfileDetails completedSwaps={0} itemsListed={n} />)
    expect(screen.getByTestId('profile-items-listed')).toHaveTextContent(text)
  })

  test('uses a line icon, not emoji, for Email verified', () => {
    render(<ProfileDetails emailVerified completedSwaps={0} itemsListed={0} />)
    const badge = screen.getByTestId('profile-email-verified')
    expect(badge.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    expect(badge.textContent).toBe('Email verified')
  })
})

describe('joinedMonth', () => {
  test.each([
    ['2027-01-15T09:30:00+00:00', 'Jan 2027'],
    ['2026-12-12T10:00:00', 'Dec 2026'],
    ['2026-05', 'May 2026'],
    ['garbage', ''],
    [null, ''],
  ])('%p -> %p', (value, month) => {
    expect(joinedMonth(value)).toBe(month)
  })
})

describe('useProfileData profile details', () => {
  const { userAPI, itemsAPI } = require('@/services/api')
  const { useProfileData } = require('@/hooks/useProfileData')

  beforeEach(() => {
    jest.clearAllMocks()
    itemsAPI.getItems.mockResolvedValue([])
  })

  test("maps another person's email_verified, joined_at and items_listed", async () => {
    userAPI.getUserByUsername.mockResolvedValue({
      id: 'u2',
      username: 'alice',
      email_verified: true,
      joined_at: '2026-11-03T12:00:00',
      items_listed: 4,
      completed_swaps: 0,
    })
    const { result } = renderHook(() => useProfileData('alice', false, null))
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.user).toMatchObject({
      email_verified: true,
      joined_at: '2026-11-03T12:00:00',
      items_listed: 4,
      swapped: 0,
    })
  })

  test('older profiles without the fields read as unverified, no date, 0 items', async () => {
    userAPI.getUserByUsername.mockResolvedValue({ id: 'u3', username: 'old' })
    const { result } = renderHook(() => useProfileData('old', false, null))
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.user).toMatchObject({ email_verified: false, joined_at: null, items_listed: 0 })
  })
})
