import React from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import ProfileSwapHistory, { CompletedSwapsLine, swapMonth } from './ProfileSwapHistory'

jest.mock('@/services/api')

const swaps = [
  {
    id: 's2',
    item_id: 'item_2',
    item_title: 'Olive jacket',
    item_image_url: '/static/images/jacket.jpg',
    role: 'gave',
    completed_at: '2027-01-14T10:00:00',
  },
  {
    id: 's1',
    item_id: 'item_1',
    item_title: 'Denim skirt',
    item_image_url: null,
    role: 'got',
    completed_at: '2026-12-01T00:30:00',
  },
]

async function renderHistory(data, count = data.length) {
  const { userAPI } = require('@/services/api')
  userAPI.getUserSwapHistory.mockResolvedValueOnce(data)
  render(<ProfileSwapHistory userId="u1" completedSwaps={count} />)
  await waitFor(() => expect(screen.queryByText('Loading swap history...')).not.toBeInTheDocument())
  return userAPI
}

describe('CompletedSwapsLine', () => {
  test('counts completed swaps in the plural', () => {
    render(<CompletedSwapsLine count={12} />)
    expect(screen.getByTestId('profile-completed-swaps')).toHaveTextContent('12 completed swaps')
  })

  test('counts one completed swap in the singular', () => {
    render(<CompletedSwapsLine count={1} />)
    expect(screen.getByTestId('profile-completed-swaps')).toHaveTextContent('1 completed swap')
    expect(screen.getByTestId('profile-completed-swaps')).not.toHaveTextContent('swaps')
  })

  test.each([0, undefined, null])('is hidden with %p completed swaps', (count) => {
    render(<CompletedSwapsLine count={count} />)
    expect(screen.queryByTestId('profile-completed-swaps')).not.toBeInTheDocument()
  })
})

describe('ProfileSwapHistory', () => {
  afterEach(() => jest.clearAllMocks())

  test('asks for the 10 most recent completed swaps of this person', async () => {
    const userAPI = await renderHistory(swaps)
    expect(userAPI.getUserSwapHistory).toHaveBeenCalledWith('u1', 10)
  })

  test('shows the heading and each swap as item, gave or got, month', async () => {
    await renderHistory(swaps)

    expect(screen.getByRole('heading', { name: 'Swap history' })).toBeInTheDocument()
    const items = within(screen.getByRole('list')).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent('Olive jacket, gave, Jan 2027')
    expect(items[1]).toHaveTextContent('Denim skirt, got, Dec 2026')
  })

  test('keeps the order the server gives (newest first)', async () => {
    await renderHistory(swaps)
    const titles = within(screen.getByRole('list'))
      .getAllByRole('link')
      .map((a) => a.textContent)
    expect(titles).toEqual(['Olive jacket', 'Denim skirt'])
  })

  test('each item links to its page', async () => {
    await renderHistory(swaps)
    expect(screen.getByRole('link', { name: 'Olive jacket' })).toHaveAttribute('href', '/product/item_2')
  })

  test('shows the item photo, or a garment glyph without one', async () => {
    await renderHistory(swaps)
    const items = within(screen.getByRole('list')).getAllByRole('listitem')
    expect(items[0].querySelector('img').getAttribute('src')).toContain('/static/images/jacket.jpg')
    expect(items[1].querySelector('img')).toBeNull()
    expect(items[1].querySelector('svg')).not.toBeNull()
  })

  test('a removed item still shows, without a link', async () => {
    await renderHistory([{ ...swaps[0], item_title: null, item_image_url: null }])
    const item = within(screen.getByRole('list')).getByRole('listitem')
    expect(item).toHaveTextContent('Removed item, gave, Jan 2027')
    expect(within(item).queryByRole('link')).not.toBeInTheDocument()
  })

  test('is hidden, and asks for nothing, with no completed swaps', async () => {
    const { userAPI } = require('@/services/api')
    render(<ProfileSwapHistory userId="u1" completedSwaps={0} />)
    expect(screen.queryByRole('heading', { name: 'Swap history' })).not.toBeInTheDocument()
    expect(userAPI.getUserSwapHistory).not.toHaveBeenCalled()
  })

  test('a failed load says so instead of breaking the profile', async () => {
    const { userAPI } = require('@/services/api')
    jest.spyOn(console, 'error').mockImplementation(() => {})
    userAPI.getUserSwapHistory.mockRejectedValueOnce(new Error('down'))
    render(<ProfileSwapHistory userId="u1" completedSwaps={3} />)
    expect(await screen.findByText("Swap history isn't available right now.")).toBeInTheDocument()
    console.error.mockRestore()
  })
})

describe('swapMonth', () => {
  test('reads the month as written, whatever the time zone', () => {
    expect(swapMonth('2026-12-01T00:30:00')).toBe('Dec 2026')
    expect(swapMonth('2027-01-31T23:59:59')).toBe('Jan 2027')
    expect(swapMonth('2027-01-31T23:59:59+05:00')).toBe('Jan 2027')
  })

  test('is empty for a missing or unreadable date', () => {
    expect(swapMonth(null)).toBe('')
    expect(swapMonth('soon')).toBe('')
  })
})
