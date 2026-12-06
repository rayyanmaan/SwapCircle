import React from 'react'
import { renderWithProviders } from '@/test-utils/renderWithProviders'
import SwapHistory from './SwapHistory'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

jest.mock('@/services/api')

describe('SwapHistory', () => {
  afterEach(() => jest.clearAllMocks())

  test('shows empty message when no swaps', async () => {
    const { itemsAPI } = require('@/services/api')
    itemsAPI.getSwapHistory = jest.fn().mockResolvedValueOnce([])
    // Simulate logged-in user
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1' }))
    renderWithProviders(<SwapHistory />)
    await waitFor(() => expect(screen.getByText('No swap history yet.')).toBeInTheDocument())
  })

  test('shows counts and filters on tabs', async () => {
    const { itemsAPI } = require('@/services/api')
    const swapData = [
      {
        id: 's1',
        requester_id: 'user_1',
        item: { id: '1', title: 'Received Item', images: [], owner_id: 'owner_1' },
        credits_required: 2,
        created_at: new Date().toISOString(),
      },
      {
        id: 's2',
        requester_id: 'other_user',
        item: { id: '2', title: 'Given Item', images: [], owner_id: 'user_1' },
        credits_required: 3,
        created_at: new Date().toISOString(),
      },
    ]
    itemsAPI.getSwapHistory = jest.fn().mockResolvedValueOnce(swapData)
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1' }))

    renderWithProviders(<SwapHistory />)
    await waitFor(() => expect(screen.queryByText('Loading swap history...')).not.toBeInTheDocument())

    // Check counts in tab labels (use role=tab to avoid matching content in items)
    const receivedTab = screen.getByRole('tab', { name: /Received/i })
    const givenTab = screen.getByRole('tab', { name: /Given Away/i })
    expect(receivedTab).toHaveTextContent('(1)')
    expect(givenTab).toHaveTextContent('(1)')

    // Clicking Received tab should filter (use userEvent to wrap actions in act)
    await userEvent.click(receivedTab)
    await waitFor(() => expect(screen.getByText('Received Item')).toBeInTheDocument())
    expect(screen.queryByText('Given Item')).not.toBeInTheDocument()
  })

  test('a declined swap shows the reason to the owner', async () => {
    const { itemsAPI } = require('@/services/api')
    itemsAPI.getSwapHistory = jest.fn().mockResolvedValueOnce([
      {
        id: 's3',
        status: 'declined_at_pickup',
        decline_reason: 'wrong_size',
        decline_note: 'Runs small',
        owner_id: 'user_1',
        requester_id: 'buyer_1',
        requester: { id: 'buyer_1', username: 'alice', full_name: 'Alice' },
        item: { id: '3', title: 'Olive jacket', images: [], owner_id: 'user_1' },
        credits_required: 3,
        created_at: new Date().toISOString(),
        declined_at: new Date().toISOString(),
      },
    ])
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1' }))

    renderWithProviders(<SwapHistory />)

    await waitFor(() =>
      expect(
        screen.getByText('Alice declined this item at pickup. Reason: wrong size.')
      ).toBeInTheDocument()
    )
    expect(screen.getByText('Note: Runs small')).toBeInTheDocument()
    expect(screen.getByText('Declined at pickup')).toBeInTheDocument()
    expect(screen.queryByText('Completed')).not.toBeInTheDocument()
  })

  test('a declined swap shows the buyer their own reason', async () => {
    const { itemsAPI } = require('@/services/api')
    itemsAPI.getSwapHistory = jest.fn().mockResolvedValueOnce([
      {
        id: 's4',
        status: 'declined_at_pickup',
        decline_reason: 'damaged',
        owner_id: 'owner_1',
        requester_id: 'user_1',
        owner: { id: 'owner_1', username: 'bob' },
        item: { id: '4', title: 'Denim skirt', images: [], owner_id: 'owner_1' },
        credits_required: 2,
        created_at: new Date().toISOString(),
      },
    ])
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1' }))

    renderWithProviders(<SwapHistory />)

    await waitFor(() =>
      expect(
        screen.getByText('You declined this item at pickup. Reason: stained or damaged.')
      ).toBeInTheDocument()
    )
  })

  const expiredSwap = {
    id: 's9',
    status: 'expired',
    owner_id: 'owner_1',
    requester_id: 'buyer_1',
    owner: { id: 'owner_1', username: 'bob', full_name: 'Bob' },
    requester: { id: 'buyer_1', username: 'alice', full_name: 'Alice' },
    item: { id: '9', title: 'Olive jacket', images: [], owner_id: 'owner_1' },
    credits_required: 3,
    created_at: new Date().toISOString(),
    expired_at: new Date().toISOString(),
  }

  // The signed-in user in these tests is user_1; put them on either side.
  function renderHistoryAs(role) {
    const { itemsAPI } = require('@/services/api')
    const swap =
      role === 'owner'
        ? { ...expiredSwap, owner_id: 'user_1', item: { ...expiredSwap.item, owner_id: 'user_1' } }
        : { ...expiredSwap, requester_id: 'user_1' }
    itemsAPI.getSwapHistory = jest.fn().mockResolvedValueOnce([swap])
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1' }))
    renderWithProviders(<SwapHistory />)
  }

  test('an expired swap tells the buyer their credits are back', async () => {
    renderHistoryAs('buyer')
    await waitFor(() =>
      expect(
        screen.getByText('This swap expired because no pickup was agreed. Your 3 credits are back.')
      ).toBeInTheDocument()
    )
    expect(screen.getByText('Expired')).toBeInTheDocument()
    expect(screen.queryByText('Completed')).not.toBeInTheDocument()
  })

  test('an expired swap tells the owner their item is listed again', async () => {
    renderHistoryAs('owner')
    await waitFor(() =>
      expect(
        screen.getByText('This swap expired because no pickup was agreed. Your item is listed again.')
      ).toBeInTheDocument()
    )
  })
})
