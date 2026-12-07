import React from 'react'
import { screen, waitFor, within, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '@/test-utils/renderWithProviders'
import ConversationView from './ConversationView'

jest.mock('@/services/api')

// The signed-in test user is user_1 (see services/__mocks__/api.js)
const bob = { id: 'owner_1', username: 'bob', full_name: 'Bob Patel' }

const approvedSwap = (extra = {}) => ({
  id: 'swap_1',
  status: 'approved',
  approved_at: '2027-01-10T09:00:00.000000',
  latest_pickup_time: '2099-01-17T09:00:00.000000',
  ...extra,
})

const conversation = (swap) => ({
  id: 'conv_1',
  item: { id: 'item_1', title: 'Olive jacket', image: null, university: 'Campus U' },
  other_user: bob,
  role: 'buyer',
  swap,
})

const card = (id, sender_id, extra = {}) => ({
  id,
  conversation_id: 'conv_1',
  sender_id,
  type: 'pickup_proposal',
  body: 'Pickup: Thu 14 Jan, 2:00 PM, Library entrance',
  created_at: '2027-01-10T10:00:00.000000',
  pickup: {
    time: '2027-01-14T14:00:00.000000',
    spot: 'Library entrance',
    note: null,
    status: 'suggested',
    proposed_by: sender_id,
    swap_id: 'swap_1',
  },
  ...extra,
})

async function renderChat({ conv, messages = [] }) {
  const api = require('@/services/api')
  api.conversationsAPI.get.mockResolvedValue(conv)
  api.conversationsAPI.getMessages.mockResolvedValue(messages)
  localStorage.setItem('token', 'fake-token')
  renderWithProviders(<ConversationView conversationId="conv_1" />)
  await waitFor(() =>
    expect(screen.queryByText('Loading conversation...')).not.toBeInTheDocument()
  )
  return api
}

describe('ConversationView pickup card', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('Suggest pickup only shows for an approved swap', async () => {
    await renderChat({ conv: conversation(approvedSwap()) })
    expect(screen.getByRole('button', { name: 'Suggest pickup' })).toBeInTheDocument()
  })

  test.each([null, { id: 'swap_1', status: 'pending' }, { id: 'swap_1', status: 'completed' }])(
    'no Suggest pickup without an approved swap (%p)',
    async (swap) => {
      await renderChat({ conv: conversation(swap) })
      expect(screen.queryByRole('button', { name: 'Suggest pickup' })).not.toBeInTheDocument()
    }
  )

  test('suggesting loads the item university spots and adds the card', async () => {
    const api = await renderChat({ conv: conversation(approvedSwap()) })

    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))
    expect(api.conversationsAPI.getPickupSpots).toHaveBeenCalledWith('Campus U')
    const sheet = await screen.findByRole('dialog')
    fireEvent.change(within(sheet).getByLabelText('Date'), { target: { value: '2098-01-14' } })
    fireEvent.change(within(sheet).getByLabelText('Time'), { target: { value: '14:00' } })
    await userEvent.click(await within(sheet).findByLabelText('Student center'))
    await userEvent.click(within(sheet).getByRole('button', { name: 'Suggest pickup' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.conversationsAPI.suggestPickup).toHaveBeenCalledWith(
      'conv_1',
      { time: '2098-01-14T14:00', spot: 'Student center', note: '' },
      expect.any(String)
    )
    const cardEl = screen.getByTestId('pickup-card')
    expect(within(cardEl).getByText('Suggested')).toBeInTheDocument()
    // It's my own suggestion: no Accept for me
    expect(within(cardEl).queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
  })

  test('a failed suggestion keeps the sheet open with the error and retries with the same id', async () => {
    const api = await renderChat({ conv: conversation(approvedSwap()) })
    api.conversationsAPI.suggestPickup.mockRejectedValueOnce(
      new Error('Pick a time within 7 days of approval.')
    )

    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))
    const sheet = await screen.findByRole('dialog')
    fireEvent.change(within(sheet).getByLabelText('Date'), { target: { value: '2098-01-14' } })
    fireEvent.change(within(sheet).getByLabelText('Time'), { target: { value: '14:00' } })
    await userEvent.click(await within(sheet).findByLabelText('Library entrance'))
    await userEvent.click(within(sheet).getByRole('button', { name: 'Suggest pickup' }))

    expect(await within(sheet).findByRole('alert')).toHaveTextContent(
      'Pick a time within 7 days of approval.'
    )
    await userEvent.click(within(sheet).getByRole('button', { name: 'Suggest pickup' }))
    const ids = api.conversationsAPI.suggestPickup.mock.calls.map((c) => c[2])
    expect(ids[0]).toBe(ids[1])
  })

  test('the other person accepts the open card and sees the agreed pickup', async () => {
    const swap = approvedSwap({ open_pickup_proposal: { message_id: 'p1', proposed_by: 'owner_1' } })
    const api = await renderChat({ conv: conversation(swap), messages: [card('p1', 'owner_1')] })
    const accepted = card('p1', 'owner_1')
    accepted.pickup = { ...accepted.pickup, status: 'accepted' }
    api.conversationsAPI.acceptPickup.mockResolvedValueOnce({
      message: accepted,
      swap: approvedSwap({
        accepted_pickup_message_id: 'p1',
        pickup_time: '2027-01-14T14:00:00.000000',
        pickup_spot: 'Library entrance',
      }),
    })

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))

    expect(api.conversationsAPI.acceptPickup).toHaveBeenCalledWith('conv_1', 'p1')
    expect(await screen.findByText('Accepted')).toBeInTheDocument()
    expect(screen.getByTestId('pickup-agreed')).toHaveTextContent(
      'Pickup agreed: Thu 14 Jan, 2:00 PM, Library entrance'
    )
    expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
  })

  test('a failed accept shows the error on the card', async () => {
    const swap = approvedSwap({ open_pickup_proposal: { message_id: 'p1', proposed_by: 'owner_1' } })
    const api = await renderChat({ conv: conversation(swap), messages: [card('p1', 'owner_1')] })
    api.conversationsAPI.acceptPickup.mockRejectedValueOnce(
      new Error('This suggestion was already accepted or replaced.')
    )

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This suggestion was already accepted or replaced.'
    )
  })

  test('Suggest another time opens the sheet', async () => {
    const swap = approvedSwap({ open_pickup_proposal: { message_id: 'p1', proposed_by: 'owner_1' } })
    await renderChat({ conv: conversation(swap), messages: [card('p1', 'owner_1')] })
    await userEvent.click(screen.getByRole('button', { name: 'Suggest another time' }))
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
  })

  test('an older card that is no longer open reads Replaced', async () => {
    const swap = approvedSwap({ open_pickup_proposal: { message_id: 'p2', proposed_by: 'user_1' } })
    await renderChat({
      conv: conversation(swap),
      messages: [
        card('p1', 'owner_1'),
        card('p2', 'user_1', { created_at: '2027-01-10T11:00:00.000000' }),
      ],
    })
    const [first, second] = screen.getAllByTestId('pickup-card')
    expect(within(first).getByText('Replaced')).toBeInTheDocument()
    expect(within(second).getByText('Suggested')).toBeInTheDocument()
  })
})
