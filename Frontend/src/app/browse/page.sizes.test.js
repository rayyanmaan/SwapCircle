import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import BrowsePage from './page'

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => '/browse',
}))
jest.mock('@/services/api')

let mockUser = null
jest.mock('@/contexts/AuthContext', () => ({
  useAuth: () => ({ user: mockUser, isAuthenticated: !!mockUser }),
}))

const item = (id, title, category, size) => ({
  id,
  title,
  description: 'x',
  category,
  size,
  credits: 2,
  status: 'available',
  owner_id: 'someone',
  images: [],
})

const items = [
  item('a1', 'Medium tee', 'Tops', 'M'),
  item('a2', 'Large jacket', 'Jackets', 'L'),
  item('a3', 'Large jeans', 'Bottoms', 'L'),
  item('a4', 'Size 42 boots', 'Shoes', 'EU 42'),
  item('a5', 'Wool scarf', 'Accessories', 'One size'),
]

async function renderBrowse(user) {
  mockUser = user
  const { itemsAPI } = require('@/services/api')
  itemsAPI.getItems = jest.fn().mockResolvedValue(items)
  itemsAPI.getUniversities = jest.fn().mockResolvedValue([])
  render(<BrowsePage />)
  await screen.findByText('Medium tee')
  return itemsAPI
}

describe('Browse sizes', () => {
  afterEach(() => jest.clearAllMocks())

  test('My sizes is hidden until a size is saved', async () => {
    await renderBrowse({ id: 'me', sizes: { tops: null, bottoms: null, shoes: null } })
    expect(screen.queryByTestId('my-sizes-switch')).not.toBeInTheDocument()
  })

  test('My sizes is hidden for guests', async () => {
    await renderBrowse(null)
    expect(screen.queryByTestId('my-sizes-switch')).not.toBeInTheDocument()
  })

  test('My sizes is off by default and applies the saved sizes when turned on', async () => {
    await renderBrowse({ id: 'me', sizes: { tops: 'M', bottoms: 'L', shoes: null } })
    const toggle = screen.getByRole('switch', { name: 'My sizes' })
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    expect(screen.getByText('Large jacket')).toBeInTheDocument()
    expect(screen.getByText('Size 42 boots')).toBeInTheDocument()

    await userEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByText('Medium tee')).toBeInTheDocument()
    expect(screen.getByText('Large jeans')).toBeInTheDocument()
    expect(screen.queryByText('Large jacket')).not.toBeInTheDocument()
    expect(screen.queryByText('Size 42 boots')).not.toBeInTheDocument()
    expect(screen.queryByText('Wool scarf')).not.toBeInTheDocument()

    await userEvent.click(toggle)
    expect(screen.getByText('Large jacket')).toBeInTheDocument()
  })

  test('ticking a size asks the backend for that size', async () => {
    const itemsAPI = await renderBrowse(null)
    expect(itemsAPI.getItems).toHaveBeenLastCalledWith({})
    const sizeFilter = screen.getByTestId('size-filter')
    await userEvent.click(sizeFilter.querySelector('input[type="checkbox"]'))
    await waitFor(() =>
      expect(itemsAPI.getItems).toHaveBeenLastCalledWith({ size: ['XS'] })
    )
  })

  test('a late response for a deselected size does not replace newer results', async () => {
    mockUser = null
    const { itemsAPI } = require('@/services/api')
    itemsAPI.getUniversities = jest.fn().mockResolvedValue([])
    const pending = {}
    itemsAPI.getItems = jest.fn((params) => {
      const key = (params.size || []).join(',') || 'all'
      if (key === 'all') return Promise.resolve(items)
      return new Promise((resolve, reject) => { pending[key] = { resolve, reject } })
    })
    render(<BrowsePage />)
    await screen.findByText('Medium tee')
    const box = (label) =>
      [...screen.getByTestId('size-filter').querySelectorAll('label')].find((l) => l.textContent.trim() === label)

    await userEvent.click(box('S'))
    await waitFor(() => expect(pending.S).toBeDefined())
    await userEvent.click(box('S'))
    await userEvent.click(box('M'))
    await waitFor(() => expect(pending.M).toBeDefined())

    pending.M.resolve([items[0]])
    await screen.findByText('Medium tee')
    expect(screen.queryByText('Large jacket')).not.toBeInTheDocument()

    pending.S.resolve([item('s1', 'Small shirt', 'Tops', 'S')])
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByText('Small shirt')).not.toBeInTheDocument()
    expect(screen.getByText('Medium tee')).toBeInTheDocument()
  })

  test('a late error for a deselected size is ignored', async () => {
    mockUser = null
    const { itemsAPI } = require('@/services/api')
    itemsAPI.getUniversities = jest.fn().mockResolvedValue([])
    const pending = {}
    itemsAPI.getItems = jest.fn((params) => {
      const key = (params.size || []).join(',') || 'all'
      if (key === 'all') return Promise.resolve(items)
      return new Promise((resolve, reject) => { pending[key] = { resolve, reject } })
    })
    render(<BrowsePage />)
    await screen.findByText('Medium tee')
    const box = (label) =>
      [...screen.getByTestId('size-filter').querySelectorAll('label')].find((l) => l.textContent.trim() === label)
    await userEvent.click(box('S'))
    await waitFor(() => expect(pending.S).toBeDefined())
    await userEvent.click(box('S'))
    await userEvent.click(box('M'))
    await waitFor(() => expect(pending.M).toBeDefined())
    pending.M.resolve([items[0]])
    await screen.findByText('Medium tee')
    pending.S.reject(new Error('Network down'))
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByText('Network down')).not.toBeInTheDocument()
    expect(screen.getByText('Medium tee')).toBeInTheDocument()
  })
})
