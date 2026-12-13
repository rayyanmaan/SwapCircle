import React from 'react'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '@/test-utils/renderWithProviders'

const pushMock = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: pushMock }) }))
jest.mock('@/services/api', () => {
  const base = jest.requireActual('@/services/__mocks__/api')
  return {
    ...base,
    userAPI: {
      getUser: jest.fn(async (id) => ({ id, username: 'bob', full_name: 'Bob Patel' })),
      getFavorites: jest.fn(async () => []),
      addFavorite: jest.fn(),
      removeFavorite: jest.fn(),
    },
    ratingAPI: { getRatingStats: jest.fn(async () => ({ average_rating: null, total_ratings: 0 })) },
  }
})

import ProductDetail from './ProductDetail'

const product = (owner_id) => ({
  id: 'item_1',
  title: 'Olive jacket',
  owner_id,
  credits: 3,
  status: 'available',
  images: [],
})

describe('ProductDetail Message button', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  const signIn = () => {
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1', username: 'tester', credits: 10 }))
  }

  test("opens the conversation about someone else's item", async () => {
    signIn()
    const { conversationsAPI } = require('@/services/api')
    renderWithProviders(<ProductDetail product={product('owner_1')} />)

    await userEvent.click(await screen.findByRole('button', { name: 'Message' }))

    await waitFor(() => expect(conversationsAPI.open).toHaveBeenCalledWith('item_1'))
    expect(pushMock).toHaveBeenCalledWith('/messages/conv_1')
  })

  test('is hidden on your own item', async () => {
    signIn()
    renderWithProviders(<ProductDetail product={product('user_1')} />)
    await screen.findByRole('button', { name: 'Your Item' })
    expect(screen.queryByRole('button', { name: 'Message' })).not.toBeInTheDocument()
  })

  test('is hidden when logged out', async () => {
    renderWithProviders(<ProductDetail product={product('owner_1')} />)
    await screen.findAllByRole('button', { name: 'Request Swap' })
    expect(screen.queryByRole('button', { name: 'Message' })).not.toBeInTheDocument()
  })
})
