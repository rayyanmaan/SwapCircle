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

describe("SwapRequests doesn't match at pickup", () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  const openSheet = async () => {
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [request({ owner })] })
    await userEvent.click(screen.getByRole('button', { name: "Doesn't match" }))
    return itemsAPI
  }

  const submitButton = () => {
    const dialog = screen.getByRole('dialog')
    return within(dialog).getByRole('button', { name: "Doesn't match" })
  }

  test("Doesn't match sits next to Got it on an approved swap", async () => {
    await renderWith({ as_owner: [], as_requester: [request({ owner })] })
    const gotIt = screen.getByRole('button', { name: 'Got it' })
    const doesntMatch = screen.getByRole('button', { name: "Doesn't match" })
    expect(gotIt.parentElement).toBe(doesntMatch.parentElement)
  })

  test("Doesn't match is not offered before approval or after completion", async () => {
    await renderWith({
      as_owner: [],
      as_requester: [
        request({ id: 'a', owner, status: 'pending' }),
        request({ id: 'b', owner, status: 'completed' }),
      ],
    })
    expect(screen.queryByRole('button', { name: "Doesn't match" })).not.toBeInTheDocument()
  })

  test('the owner never sees Doesn\'t match', async () => {
    await renderWith({ as_owner: [request({ requester: buyer })], as_requester: [] })
    expect(screen.queryByRole('button', { name: "Doesn't match" })).not.toBeInTheDocument()
  })

  test('the reason sheet shows the four reasons and the note', async () => {
    await openSheet()
    const dialog = screen.getByRole('dialog', { name: "What's wrong with the item?" })
    for (const label of ['Stained or damaged', 'Wrong size', 'Not as pictured', 'Something else']) {
      expect(within(dialog).getByRole('radio', { name: label })).toBeInTheDocument()
    }
    expect(within(dialog).getByPlaceholderText('Add a short note (optional)')).toBeInTheDocument()
    expect(submitButton()).toBeDisabled()
  })

  test('picking a reason and submitting declines and shows the refund', async () => {
    const itemsAPI = await openSheet()
    itemsAPI.getSwapRequests.mockResolvedValue({
      as_owner: [],
      as_requester: [
        request({ owner, status: 'declined_at_pickup', decline_reason: 'wrong_size' }),
      ],
    })

    await userEvent.click(screen.getByRole('radio', { name: 'Wrong size' }))
    await userEvent.click(submitButton())

    await waitFor(() =>
      expect(itemsAPI.declineAtPickup).toHaveBeenCalledWith('req_1', 'wrong_size', '')
    )
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Your 3 credits are back.')
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Got it' })).not.toBeInTheDocument()
    expect(screen.getByText('Declined at pickup')).toBeInTheDocument()
  })

  test('the note is sent along with the reason', async () => {
    const itemsAPI = await openSheet()
    await userEvent.click(screen.getByRole('radio', { name: 'Stained or damaged' }))
    await userEvent.type(
      screen.getByPlaceholderText('Add a short note (optional)'),
      '  Stain on the sleeve '
    )
    await userEvent.click(submitButton())
    await waitFor(() =>
      expect(itemsAPI.declineAtPickup).toHaveBeenCalledWith(
        'req_1',
        'damaged',
        'Stain on the sleeve'
      )
    )
  })

  test('Something else needs a note before it can be sent', async () => {
    const itemsAPI = await openSheet()
    await userEvent.click(screen.getByRole('radio', { name: 'Something else' }))
    expect(submitButton()).toBeDisabled()

    const note = screen.getByPlaceholderText('Add a short note (optional)')
    await userEvent.type(note, '   ')
    expect(submitButton()).toBeDisabled()

    await userEvent.type(note, 'Zip is broken')
    expect(submitButton()).toBeEnabled()
    await userEvent.click(submitButton())
    await waitFor(() =>
      expect(itemsAPI.declineAtPickup).toHaveBeenCalledWith('req_1', 'other', 'Zip is broken')
    )
  })

  test('the note stops at 300 characters', async () => {
    await openSheet()
    const note = screen.getByPlaceholderText('Add a short note (optional)')
    expect(note).toHaveAttribute('maxLength', '300')
  })

  test('Back closes the sheet without declining', async () => {
    const itemsAPI = await openSheet()
    await userEvent.click(screen.getByRole('radio', { name: 'Wrong size' }))
    await userEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(itemsAPI.declineAtPickup).not.toHaveBeenCalled()
  })

  test('a failed decline keeps the sheet open with the error', async () => {
    const itemsAPI = await openSheet()
    itemsAPI.declineAtPickup.mockRejectedValueOnce(new Error('Swap request is not approved'))

    await userEvent.click(screen.getByRole('radio', { name: 'Wrong size' }))
    await userEvent.click(submitButton())

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Swap request is not approved')
    )
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  test('a declined swap shows the buyer the reason and the refund', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [
        request({ owner, status: 'declined_at_pickup', decline_reason: 'not_as_pictured' }),
      ],
    })
    expect(
      screen.getByText(
        'You declined this item at pickup. Reason: not as pictured. Your 3 credits were refunded.'
      )
    ).toBeInTheDocument()
  })
})

describe('SwapRequests finishing a decline', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  const unfinished = (overrides = {}) =>
    request({
      owner,
      status: 'declined_at_pickup',
      decline_reason: 'wrong_size',
      decline_note: 'Runs small',
      decline_settled: false,
      ...overrides,
    })

  test('a decline whose refund did not go through says so and offers Try again', async () => {
    await renderWith({ as_owner: [], as_requester: [unfinished()] })

    expect(
      screen.getByText("You declined this item at pickup. Your refund hasn't gone through yet.")
    ).toBeInTheDocument()
    expect(screen.queryByText(/were refunded/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Got it' })).not.toBeInTheDocument()
  })

  test('a refunded decline waiting on the item says the credits are back', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [unfinished({ refunded_at: new Date().toISOString() })],
    })
    expect(
      screen.getByText(
        "You declined this item at pickup. Your 3 credits are back, but the item isn't back on the app yet."
      )
    ).toBeInTheDocument()
  })

  test('Try again finishes the decline with the first reason', async () => {
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [unfinished()] })
    itemsAPI.getSwapRequests.mockResolvedValue({
      as_owner: [],
      as_requester: [unfinished({ decline_settled: true })],
    })

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

    await waitFor(() =>
      expect(itemsAPI.declineAtPickup).toHaveBeenCalledWith('req_1', 'wrong_size', 'Runs small')
    )
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Your 3 credits are back.')
    )
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  test('a failed Try again shows the error and keeps the button', async () => {
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [unfinished()] })
    itemsAPI.declineAtPickup.mockRejectedValueOnce(
      new Error("Your decline is saved, but the refund didn't go through. Please try again.")
    )

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent("the refund didn't go through")
    )
    expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled()
  })

  test('older declines without the settled flag read as refunded', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [unfinished({ decline_settled: undefined })],
    })
    expect(screen.getByText(/Your 3 credits were refunded\./)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })
})
