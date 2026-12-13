import React from 'react'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '@/test-utils/renderWithProviders'
import SwapRequests from './SwapRequests'

jest.mock('@/services/api')

const item = { id: 'item_1', title: 'Olive jacket', images: [], owner_id: 'owner_1' }
const owner = { id: 'owner_1', username: 'bob', full_name: 'Bob Patel' }
const buyer = { id: 'user_1', username: 'alice', full_name: 'Alice' }

function request(overrides = {}) {
  return {
    id: 'req_1',
    item_id: 'item_1',
    item,
    credits_required: 3,
    status: 'approved',
    created_at: new Date().toISOString(),
    ...overrides,
  }
}

async function renderWith(data) {
  const { itemsAPI } = require('@/services/api')
  itemsAPI.getSwapRequests = jest.fn().mockResolvedValue(data)
  localStorage.setItem('token', 'fake-token')
  renderWithProviders(<SwapRequests />)
  await waitFor(() =>
    expect(screen.queryByText('Loading swap requests...')).not.toBeInTheDocument()
  )
  return itemsAPI
}

describe('SwapRequests credit hold', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('buyer sees the hold text and Got it on an approved swap', async () => {
    await renderWith({ as_owner: [], as_requester: [request({ owner })] })

    expect(
      screen.getByText('Your 3 credits are on hold until you have the item.')
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Got it' })).toBeInTheDocument()
    expect(screen.queryByText('Cancel Request')).not.toBeInTheDocument()
  })

  test('Got it asks to confirm, then confirms and shows Swap complete', async () => {
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [request({ owner })] })
    itemsAPI.getSwapRequests.mockResolvedValue({
      as_owner: [],
      as_requester: [request({ owner, status: 'completed' })],
    })

    await userEvent.click(screen.getByRole('button', { name: 'Got it' }))
    expect(screen.getByText('Confirm you have the item?')).toBeInTheDocument()
    expect(screen.getByText('Your 3 credits will go to Bob Patel.')).toBeInTheDocument()

    // The dialog's confirm button is the second "Got it" on screen
    const buttons = screen.getAllByRole('button', { name: 'Got it' })
    await userEvent.click(buttons[buttons.length - 1])

    await waitFor(() => expect(itemsAPI.confirmSwap).toHaveBeenCalledWith('req_1'))
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Swap complete.'))
    expect(screen.queryByText('Confirm you have the item?')).not.toBeInTheDocument()
  })

  test('closing the dialog does not confirm', async () => {
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [request({ owner })] })

    await userEvent.click(screen.getByRole('button', { name: 'Got it' }))
    await userEvent.click(screen.getByRole('button', { name: 'Not yet' }))

    expect(itemsAPI.confirmSwap).not.toHaveBeenCalled()
  })

  test('single credit reads naturally', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, credits_required: 1 })],
    })
    expect(
      screen.getByText('Your 1 credit is on hold until you have the item.')
    ).toBeInTheDocument()
  })

  test('owner sees reserved credits, not approve buttons, once approved', async () => {
    await renderWith({ as_owner: [request({ requester: buyer })], as_requester: [] })

    expect(
      screen.getByText(/3 credits are reserved for you\. You.ll get them when Alice confirms\./)
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Got it' })).not.toBeInTheDocument()
  })

  test('owner still gets Approve and Reject on a pending request', async () => {
    await renderWith({
      as_owner: [request({ requester: buyer, status: 'pending' })],
      as_requester: [],
    })
    const card = screen.getByText('Olive jacket').closest('div.border')
    expect(within(card).getByRole('button', { name: 'Approve' })).toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Reject' })).toBeInTheDocument()
  })

  test('completed swap shows Swap complete for the buyer', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, status: 'completed' })],
    })
    expect(screen.getByText('Swap complete.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Got it' })).not.toBeInTheDocument()
  })
})
