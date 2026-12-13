import React from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import PickupCard, { pickupCardStatus, isOpenSuggestion } from './PickupCard'
import PickupSuggestModal from './PickupSuggestModal'

const card = (id, status = 'suggested', extra = {}) => ({
  id,
  type: 'pickup_proposal',
  sender_id: 'owner_1',
  body: 'Pickup: Thu 14 Jan, 2:00 PM, Library entrance',
  created_at: '2027-01-10T10:00:00.000000',
  pickup: {
    time: '2027-01-14T14:00:00.000000',
    spot: 'Library entrance',
    note: 'by the front desk',
    status,
    proposed_by: 'owner_1',
    swap_id: 'swap_1',
    ...extra,
  },
})

const swap = (extra = {}) => ({ id: 'swap_1', status: 'approved', ...extra })

describe('PickupCard status', () => {
  test('the swap decides which card is open or accepted', () => {
    expect(pickupCardStatus(card('m1'), swap({ open_pickup_proposal: { message_id: 'm1' } }))).toBe('suggested')
    expect(pickupCardStatus(card('m1'), swap({ accepted_pickup_message_id: 'm1' }))).toBe('accepted')
    expect(pickupCardStatus(card('m1'), swap({ open_pickup_proposal: { message_id: 'm2' } }))).toBe('replaced')
  })

  test('a card from an earlier swap keeps its stored status', () => {
    expect(pickupCardStatus(card('m1', 'accepted', { swap_id: 'old' }), swap())).toBe('accepted')
  })

  test('only the open card of an approved swap can be accepted', () => {
    const open = swap({ open_pickup_proposal: { message_id: 'm1' } })
    expect(isOpenSuggestion(card('m1'), open)).toBe(true)
    expect(isOpenSuggestion(card('m1'), { ...open, status: 'completed' })).toBe(false)
    expect(isOpenSuggestion(card('m2'), open)).toBe(false)
  })
})

describe('PickupCard', () => {
  const open = swap({ open_pickup_proposal: { message_id: 'm1' } })

  test('shows the pickup line, the note and the status', () => {
    render(<PickupCard message={card('m1')} swap={open} mine={false} />)
    expect(screen.getByText('Pickup: Thu 14 Jan, 2:00 PM, Library entrance')).toBeInTheDocument()
    expect(screen.getByText('by the front desk')).toBeInTheDocument()
    expect(screen.getByText('Suggested')).toBeInTheDocument()
  })

  test('the other person can Accept or Suggest another time', async () => {
    const onAccept = jest.fn()
    const onSuggestAnother = jest.fn()
    render(
      <PickupCard
        message={card('m1')}
        swap={open}
        mine={false}
        onAccept={onAccept}
        onSuggestAnother={onSuggestAnother}
      />
    )
    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    await userEvent.click(screen.getByRole('button', { name: 'Suggest another time' }))
    expect(onAccept).toHaveBeenCalledWith(expect.objectContaining({ id: 'm1' }))
    expect(onSuggestAnother).toHaveBeenCalled()
  })

  test('the person who suggested it cannot accept it', () => {
    render(<PickupCard message={card('m1')} swap={open} mine />)
    expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
  })

  test('accepted and replaced cards have no buttons', () => {
    const { rerender } = render(
      <PickupCard message={card('m1')} swap={swap({ accepted_pickup_message_id: 'm1' })} mine={false} />
    )
    expect(screen.getByText('Accepted')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()

    rerender(<PickupCard message={card('m1')} swap={swap({ open_pickup_proposal: { message_id: 'm2' } })} mine={false} />)
    expect(screen.getByText('Replaced')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  test('a card the server says can no longer be accepted offers only Suggest another time', async () => {
    // The open suggestion's time has passed, so the swap asks for a new one.
    const stale = { ...open, next_actor: 'either', next_action: 'suggest_pickup' }
    const onSuggestAnother = jest.fn()
    render(<PickupCard message={card('m1')} swap={stale} mine={false} onSuggestAnother={onSuggestAnother} />)
    expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Suggest another time' }))
    expect(onSuggestAnother).toHaveBeenCalled()
  })

  test('a past card after an agreed pickup offers no Accept either', () => {
    const stale = { ...open, pickup_time: '2027-01-13T10:00:00', next_actor: 'buyer', next_action: 'confirm_or_decline_item' }
    render(<PickupCard message={card('m1')} swap={stale} mine={false} />)
    expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Suggest another time' })).toBeInTheDocument()
  })

  test('Accept stays while the server asks for an answer, or says nothing', () => {
    const answering = { ...open, next_actor: 'buyer', next_action: 'respond_to_pickup' }
    const { rerender } = render(<PickupCard message={card('m1')} swap={answering} mine={false} />)
    expect(screen.getByRole('button', { name: 'Accept' })).toBeInTheDocument()
    rerender(<PickupCard message={card('m1')} swap={open} mine={false} />)
    expect(screen.getByRole('button', { name: 'Accept' })).toBeInTheDocument()
  })

  test('the suggester never gets Suggest another time on a stale card either', () => {
    const stale = { ...open, next_actor: 'either', next_action: 'suggest_pickup' }
    render(<PickupCard message={card('m1')} swap={stale} mine />)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  test('shows an accept error on the card', () => {
    render(<PickupCard message={card('m1')} swap={open} mine={false} error="Could not accept." />)
    expect(screen.getByRole('alert')).toHaveTextContent('Could not accept.')
  })
})

describe('PickupSuggestModal', () => {
  const now = () => new Date(2027, 0, 11, 9, 0)
  const spots = ['Library entrance', 'Student center']

  function renderSheet(props = {}) {
    const onSubmit = jest.fn()
    render(
      <PickupSuggestModal
        isOpen
        spots={spots}
        latestTime="2027-01-17T09:00:00.000000"
        now={now}
        onSubmit={onSubmit}
        onCancel={jest.fn()}
        {...props}
      />
    )
    return onSubmit
  }

  async function fill(date, time, spot = 'Student center') {
    const { fireEvent } = require('@testing-library/react')
    fireEvent.change(screen.getByLabelText('Date'), { target: { value: date } })
    fireEvent.change(screen.getByLabelText('Time'), { target: { value: time } })
    await userEvent.click(screen.getByLabelText(spot))
  }

  test('lists the spots and sends the date, time, spot and note', async () => {
    const onSubmit = renderSheet()
    expect(screen.getByRole('heading', { name: 'Suggest pickup' })).toBeInTheDocument()
    await fill('2027-01-14', '14:00')
    await userEvent.type(screen.getByLabelText('Note (optional)'), ' by the desk ')
    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))

    expect(onSubmit).toHaveBeenCalledWith({
      time: '2027-01-14T14:00',
      spot: 'Student center',
      note: 'by the desk',
    })
  })

  test('needs a date, a time and a spot', async () => {
    renderSheet()
    expect(screen.getByRole('button', { name: 'Suggest pickup' })).toBeDisabled()
  })

  test('a time more than 7 days after approval is refused', async () => {
    const onSubmit = renderSheet()
    await fill('2027-01-17', '09:01')
    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Pick a time within 7 days of approval.')
    expect(onSubmit).not.toHaveBeenCalled()
  })

  test('a time in the past is refused', async () => {
    const onSubmit = renderSheet()
    await fill('2027-01-11', '08:00')
    await userEvent.click(screen.getByRole('button', { name: 'Suggest pickup' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Pick a time in the future.')
    expect(onSubmit).not.toHaveBeenCalled()
  })

  test('the date picker stops at the last allowed day', () => {
    renderSheet()
    expect(screen.getByLabelText('Date')).toHaveAttribute('min', '2027-01-11')
    expect(screen.getByLabelText('Date')).toHaveAttribute('max', '2027-01-17')
  })

  test('shows an error from the server', () => {
    renderSheet({ error: 'Pick a spot from the list.' })
    expect(screen.getByRole('alert')).toHaveTextContent('Pick a spot from the list.')
  })
})
