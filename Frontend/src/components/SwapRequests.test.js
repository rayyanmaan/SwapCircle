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

  async function confirmGotIt() {
    await userEvent.click(screen.getByRole('button', { name: 'Got it' }))
    const buttons = screen.getAllByRole('button', { name: 'Got it' })
    await userEvent.click(buttons[buttons.length - 1])
  }

  test('after Got it the buyer is asked to review the owner', async () => {
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [request({ owner })] })
    itemsAPI.getSwapRequests.mockResolvedValue({ as_owner: [], as_requester: [] })

    await confirmGotIt()

    expect(
      await screen.findByRole('dialog', { name: 'How was your swap with Bob Patel?' })
    ).toBeInTheDocument()
  })

  test('posting the review sends it for this swap and closes the prompt', async () => {
    const { ratingAPI } = require('@/services/api')
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [request({ owner })] })
    itemsAPI.getSwapRequests.mockResolvedValue({ as_owner: [], as_requester: [] })
    await confirmGotIt()
    await screen.findByRole('dialog', { name: /How was your swap/ })

    await userEvent.click(screen.getByRole('radio', { name: '5 stars' }))
    await userEvent.click(screen.getByRole('button', { name: 'Post review' }))

    expect(ratingAPI.createReview).toHaveBeenCalledWith(
      expect.objectContaining({ swapRequestId: 'req_1', stars: 5 })
    )
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: /How was your swap/ })).not.toBeInTheDocument()
    )
  })

  test('Not now closes the prompt without a review', async () => {
    const { ratingAPI } = require('@/services/api')
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [request({ owner })] })
    itemsAPI.getSwapRequests.mockResolvedValue({ as_owner: [], as_requester: [] })
    await confirmGotIt()
    await screen.findByRole('dialog', { name: /How was your swap/ })

    await userEvent.click(screen.getByRole('button', { name: 'Not now' }))

    expect(screen.queryByRole('dialog', { name: /How was your swap/ })).not.toBeInTheDocument()
    expect(ratingAPI.createReview).not.toHaveBeenCalled()
  })

  test('a failed Got it does not ask for a review', async () => {
    const itemsAPI = await renderWith({ as_owner: [], as_requester: [request({ owner })] })
    itemsAPI.confirmSwap.mockRejectedValueOnce(new Error('Swap request is not approved'))
    window.alert = jest.fn()

    await confirmGotIt()

    await waitFor(() => expect(window.alert).toHaveBeenCalled())
    expect(screen.queryByRole('dialog', { name: /How was your swap/ })).not.toBeInTheDocument()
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
      as_owner: [
        request({
          requester: buyer,
          status: 'pending',
          next_actor: 'owner',
          next_action: 'approve_or_decline',
        }),
      ],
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
    // The tracker says how it ended, with the reason; the card says the refund.
    expect(screen.getByTestId('swap-tracker-ended')).toHaveTextContent(
      'Declined at pickup. Reason: not as pictured.'
    )
    expect(screen.getByText('Your 3 credits were refunded.')).toBeInTheDocument()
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

describe('SwapRequests pickup deadline', () => {
  const inDays = (days) => {
    const date = new Date(Date.now() + days * 24 * 60 * 60 * 1000)
    // Server-style local ISO time with microseconds
    const pad = (n, w = 2) => String(n).padStart(w, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
      date.getHours()
    )}:${pad(date.getMinutes())}:${pad(date.getSeconds())}.000000`
  }

  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('the buyer sees the date to agree a pickup by and the days left', async () => {
    const { formatPickupDate } = require('@/utils/pickupDeadline')
    const pickup_by = inDays(2.5)
    await renderWith({ as_owner: [], as_requester: [request({ owner, pickup_by })] })

    expect(
      screen.getByText(`Agree a pickup by ${formatPickupDate(pickup_by)}`)
    ).toBeInTheDocument()
    expect(screen.getByText('3 days left to agree a pickup')).toBeInTheDocument()
  })

  test('the owner sees the same deadline', async () => {
    await renderWith({
      as_owner: [request({ requester: buyer, pickup_by: inDays(0.5) })],
      as_requester: [],
    })

    expect(screen.getByTestId('pickup-deadline')).toBeInTheDocument()
    expect(screen.getByText('1 day left to agree a pickup')).toBeInTheDocument()
  })

  test('no deadline once a pickup is agreed or before approval', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [
        request({ id: 'r1', owner, pickup_by: inDays(2), pickup_time: inDays(1) }),
        request({ id: 'r2', owner, status: 'pending', pickup_by: inDays(2) }),
      ],
    })

    expect(screen.queryByTestId('pickup-deadline')).not.toBeInTheDocument()
  })

  test('both people see "Pickup time passed" on an overdue swap', async () => {
    await renderWith({
      as_owner: [
        request({ id: 'o1', requester: buyer, overdue: true, pickup_time: inDays(-2), pickup_by: inDays(-1) }),
      ],
      as_requester: [
        request({ id: 'b1', owner, overdue: true, pickup_time: inDays(-2), pickup_by: inDays(-1) }),
      ],
    })

    expect(screen.getAllByText('Pickup time passed')).toHaveLength(2)
    expect(screen.queryByTestId('pickup-deadline')).not.toBeInTheDocument()
    // The buyer can still finish the swap.
    expect(screen.getByRole('button', { name: 'Got it' })).toBeInTheDocument()
  })

  test('an expired swap tells the buyer their credits are back', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, status: 'expired', expired_at: inDays(-1) })],
    })

    expect(screen.getByText('Expired')).toBeInTheDocument()
    expect(
      screen.getByText('This swap expired because no pickup was agreed. Your 3 credits are back.')
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Got it' })).not.toBeInTheDocument()
  })
})

describe('SwapRequests agreed pickup', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  const agreed = {
    pickup_by: '2027-01-15T14:00:00.000000',
    pickup_time: '2027-01-14T14:00:00.000000',
    pickup_spot: 'Library entrance',
  }

  test('both people see the agreed time and spot instead of the deadline', async () => {
    await renderWith({
      as_owner: [request({ id: 'o1', requester: buyer, ...agreed })],
      as_requester: [request({ id: 'b1', owner, ...agreed })],
    })

    expect(
      screen.getAllByText('Pickup agreed: Thu 14 Jan, 2:00 PM, Library entrance')
    ).toHaveLength(2)
    expect(screen.queryByTestId('pickup-deadline')).not.toBeInTheDocument()
  })

  test('an overdue agreed pickup shows both lines', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, overdue: true, ...agreed })],
    })
    expect(screen.getByTestId('pickup-agreed')).toBeInTheDocument()
    expect(screen.getByText('Pickup time passed')).toBeInTheDocument()
  })
})

describe('SwapRequests progress tracker', () => {
  const { useRouter } = require('next/navigation')

  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  const pendingForOwner = () =>
    request({
      requester: buyer,
      status: 'pending',
      next_actor: 'owner',
      next_action: 'approve_or_decline',
    })

  test('the owner approves from the tracker with the same API call', async () => {
    const itemsAPI = await renderWith({ as_owner: [pendingForOwner()], as_requester: [] })

    expect(screen.getByTestId('swap-tracker-next')).toHaveTextContent(
      'Your turn. Approve or decline this request.'
    )
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    const dialogButtons = screen.getAllByRole('button', { name: 'Approve' })
    await userEvent.click(dialogButtons[dialogButtons.length - 1])

    await waitFor(() => expect(itemsAPI.approveSwapRequest).toHaveBeenCalledWith('item_1', 'req_1'))
  })

  test('the owner rejects from the tracker with the same API call', async () => {
    const itemsAPI = await renderWith({ as_owner: [pendingForOwner()], as_requester: [] })

    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    const dialogButtons = screen.getAllByRole('button', { name: 'Reject' })
    await userEvent.click(dialogButtons[dialogButtons.length - 1])

    await waitFor(() => expect(itemsAPI.rejectSwapRequest).toHaveBeenCalledWith('item_1', 'req_1'))
  })

  test('the buyer waits on the owner by name and can still cancel', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, status: 'pending', next_actor: 'owner', next_action: 'approve_or_decline' })],
    })

    expect(screen.getByTestId('swap-tracker-next')).toHaveTextContent(
      'Waiting on Bob Patel to approve or decline.'
    )
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    expect(screen.getByText('Cancel Request')).toBeInTheDocument()
  })

  test('Suggest pickup opens the swap\'s conversation', async () => {
    const itemsAPI = await renderWith({
      as_owner: [],
      as_requester: [request({ owner, next_actor: 'either', next_action: 'suggest_pickup' })],
    })

    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))

    await waitFor(() => expect(itemsAPI.openSwapConversation).toHaveBeenCalledWith('req_1'))
    expect(useRouter().push).toHaveBeenCalledWith('/messages/conv_1')
  })

  test('the owner can suggest a pickup too', async () => {
    const itemsAPI = await renderWith({
      as_owner: [request({ requester: buyer, next_actor: 'either', next_action: 'suggest_pickup' })],
      as_requester: [],
    })

    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))

    await waitFor(() => expect(itemsAPI.openSwapConversation).toHaveBeenCalledWith('req_1'))
  })

  test('Answer suggestion opens the conversation for whoever must answer', async () => {
    const itemsAPI = await renderWith({
      as_owner: [request({ requester: buyer, next_actor: 'owner', next_action: 'respond_to_pickup' })],
      as_requester: [],
    })

    expect(screen.getByTestId('swap-tracker-next')).toHaveTextContent(
      'Your turn. Accept or suggest another time.'
    )
    await userEvent.click(screen.getByRole('button', { name: 'Answer suggestion' }))
    await waitFor(() => expect(itemsAPI.openSwapConversation).toHaveBeenCalledWith('req_1'))
  })

  test('a conversation that won\'t open says so', async () => {
    const itemsAPI = await renderWith({
      as_owner: [],
      as_requester: [request({ owner, next_actor: 'either', next_action: 'suggest_pickup' })],
    })
    itemsAPI.openSwapConversation.mockRejectedValueOnce(new Error('No conversation'))
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {})
    jest.spyOn(console, 'error').mockImplementation(() => {})

    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))

    await waitFor(() => expect(alertSpy).toHaveBeenCalledWith('No conversation'))
    expect(useRouter().push).not.toHaveBeenCalled()
    alertSpy.mockRestore()
    console.error.mockRestore()
  })

  test('before a pickup is agreed the buyer can still tap Got it', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, next_actor: 'either', next_action: 'suggest_pickup' })],
    })

    expect(screen.getAllByRole('button', { name: 'Got it' })).toHaveLength(1)
    expect(screen.getAllByRole('button', { name: "Doesn't match" })).toHaveLength(1)
  })

  test('before a pickup is agreed the tracker holds the only primary button', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, next_actor: 'either', next_action: 'suggest_pickup' })],
    })

    expect(screen.getByRole('button', { name: 'Suggest pickup' })).toHaveClass('btn-primary')
    expect(screen.getByRole('button', { name: 'Got it' })).not.toHaveClass('btn-primary')
    expect(screen.getByRole('button', { name: 'Got it' })).toHaveClass('btn-secondary')
  })

  test('once a pickup is agreed, Got it sits under the line, once, with the same API call', async () => {
    const itemsAPI = await renderWith({
      as_owner: [],
      as_requester: [
        request({
          owner,
          pickup_time: '2027-01-02T14:00:00',
          pickup_spot: 'Library entrance',
          next_actor: 'buyer',
          next_action: 'confirm_or_decline_item',
        }),
      ],
    })

    const tracker = screen.getByTestId('swap-tracker')
    expect(screen.getAllByRole('button', { name: 'Got it' })).toHaveLength(1)
    expect(screen.getAllByRole('button', { name: "Doesn't match" })).toHaveLength(1)
    await userEvent.click(within(tracker).getByRole('button', { name: 'Got it' }))
    const buttons = screen.getAllByRole('button', { name: 'Got it' })
    await userEvent.click(buttons[buttons.length - 1])

    await waitFor(() => expect(itemsAPI.confirmSwap).toHaveBeenCalledWith('req_1'))
  })

  test('Doesn\'t match under the line opens the same decline sheet', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [
        request({ owner, pickup_time: '2027-01-02T14:00:00', next_actor: 'buyer', next_action: 'confirm_or_decline_item' }),
      ],
    })

    await userEvent.click(within(screen.getByTestId('swap-tracker')).getByRole('button', { name: "Doesn't match" }))

    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  test('the owner waits on the buyer after an agreed pickup, with no button', async () => {
    await renderWith({
      as_owner: [
        request({ requester: buyer, pickup_time: '2027-01-02T14:00:00', next_actor: 'buyer', next_action: 'confirm_or_decline_item' }),
      ],
      as_requester: [],
    })

    expect(screen.getByTestId('swap-tracker-next')).toHaveTextContent(
      'Waiting on Alice to confirm after pickup.'
    )
    expect(within(screen.getByTestId('swap-tracker')).queryByRole('button')).not.toBeInTheDocument()
  })

  test('Pickup time passed shows above the line', async () => {
    await renderWith({
      as_owner: [],
      as_requester: [
        request({
          owner,
          overdue: true,
          pickup_time: '2026-01-02T14:00:00',
          pickup_spot: 'Library entrance',
          next_actor: 'buyer',
          next_action: 'confirm_or_decline_item',
        }),
      ],
    })

    const tracker = screen.getByTestId('swap-tracker')
    const ids = Array.from(tracker.querySelectorAll('[data-testid]')).map((n) => n.dataset.testid)
    expect(ids.indexOf('pickup-overdue')).toBeGreaterThan(-1)
    expect(ids.indexOf('pickup-overdue')).toBeLessThan(ids.indexOf('swap-tracker-next'))
  })

  test.each([
    ['completed', {}, 'Swap complete.'],
    ['rejected', {}, 'Declined by the owner.'],
    ['cancelled', {}, 'Cancelled.'],
    ['declined_at_pickup', { decline_reason: 'wrong_size' }, 'Declined at pickup. Reason: wrong size.'],
    ['expired', {}, 'Expired, no pickup agreed.'],
  ])('a %s swap says how it ended', async (status, extra, text) => {
    await renderWith({
      as_owner: [],
      as_requester: [request({ owner, status, next_actor: 'none', next_action: 'none', ...extra })],
    })

    expect(screen.getByTestId('swap-tracker-ended')).toHaveTextContent(text)
    expect(screen.queryByTestId('swap-tracker-next')).not.toBeInTheDocument()
  })
})
