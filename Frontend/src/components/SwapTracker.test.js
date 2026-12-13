import React from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import SwapTracker, {
  CompactSwapTracker,
  STEPS,
  endedText,
  isMyTurn,
  nextLine,
  trackerState,
} from './SwapTracker'

const pending = { status: 'pending', next_actor: 'owner', next_action: 'approve_or_decline' }
const suggest = { status: 'approved', next_actor: 'either', next_action: 'suggest_pickup' }
const respondOwner = {
  status: 'approved',
  next_actor: 'owner',
  next_action: 'respond_to_pickup',
  open_pickup_proposal: { message_id: 'm1', proposed_by: 'buyer_1' },
}
const confirm = {
  status: 'approved',
  pickup_time: '2027-01-02T14:00:00',
  pickup_spot: 'Library entrance',
  next_actor: 'buyer',
  next_action: 'confirm_or_decline_item',
}
const ended = (status, extra = {}) => ({ status, next_actor: 'none', next_action: 'none', ...extra })

function stepStates() {
  return within(screen.getByRole('list', { name: 'Swap progress' }))
    .getAllByRole('listitem')
    .map((li) => li.getAttribute('data-step-state'))
}

function renderTracker(swap, role, handlers = {}) {
  render(<SwapTracker swap={swap} viewerRole={role} otherName="Bob" {...handlers} />)
}

describe('steps', () => {
  test('there are four steps, in order, with their labels', () => {
    renderTracker(pending, 'owner')
    const labels = within(screen.getByRole('list', { name: 'Swap progress' }))
      .getAllByRole('listitem')
      .map((li) => li.textContent.replace(/,.*$/, ''))
    expect(labels).toEqual(['Requested', 'Approved', 'Pickup agreed', 'Completed'])
    expect(STEPS).toHaveLength(4)
  })

  test.each([
    ['pending', pending, ['current', 'later', 'later', 'later']],
    ['approved, no pickup', suggest, ['done', 'current', 'later', 'later']],
    ['approved, open suggestion', respondOwner, ['done', 'current', 'later', 'later']],
    ['approved, pickup agreed', confirm, ['done', 'done', 'current', 'later']],
    ['completed', ended('completed', { pickup_time: 'x' }), ['done', 'done', 'done', 'done']],
    ['rejected', ended('rejected'), ['done', 'later', 'later', 'later']],
    ['cancelled', ended('cancelled'), ['done', 'later', 'later', 'later']],
    ['expired', ended('expired'), ['done', 'done', 'later', 'later']],
    ['declined at pickup, no agreed time', ended('declined_at_pickup'), ['done', 'done', 'later', 'later']],
    ['declined at pickup after agreeing', ended('declined_at_pickup', { pickup_time: 'x' }), ['done', 'done', 'done', 'later']],
  ])('%s: done steps filled, current outlined, later plain', (_, swap, expected) => {
    renderTracker(swap, 'buyer')
    expect(stepStates()).toEqual(expected)
  })

  test('the current step is marked for screen readers', () => {
    renderTracker(suggest, 'buyer')
    const current = screen.getByRole('listitem', { current: 'step' })
    expect(current).toHaveTextContent('Approved')
  })

  test('an ended swap has no current step', () => {
    renderTracker(ended('expired'), 'buyer')
    expect(screen.queryByRole('listitem', { current: 'step' })).not.toBeInTheDocument()
  })

  test('trackerState never goes past the last step for unknown statuses', () => {
    expect(trackerState({ status: 'mystery' })).toEqual({ reached: 0, active: false })
    expect(trackerState(undefined)).toEqual({ reached: 0, active: false })
  })
})

describe('who acts next', () => {
  test.each([
    [pending, 'owner', 'Your turn. Approve or decline this request.'],
    [pending, 'buyer', 'Waiting on Bob to approve or decline.'],
    [suggest, 'owner', 'Your turn. Suggest a pickup time and place.'],
    [suggest, 'buyer', 'Your turn. Suggest a pickup time and place.'],
    [respondOwner, 'owner', 'Your turn. Accept or suggest another time.'],
    [respondOwner, 'buyer', 'Waiting on Bob to answer your pickup suggestion.'],
    [{ ...respondOwner, next_actor: 'buyer' }, 'buyer', 'Your turn. Accept or suggest another time.'],
    [{ ...respondOwner, next_actor: 'buyer' }, 'owner', 'Waiting on Bob to answer your pickup suggestion.'],
    [confirm, 'buyer', "Your turn. Tap Got it when you have the item, or Doesn't match."],
    [confirm, 'owner', 'Waiting on Bob to confirm after pickup.'],
  ])('%o as %s reads "%s"', (swap, role, text) => {
    renderTracker(swap, role)
    expect(screen.getByTestId('swap-tracker-next')).toHaveTextContent(text)
    expect(nextLine(swap, role, 'Bob')).toBe(text)
  })

  test('a suggestion either person can answer is their turn for both', () => {
    const swap = { ...respondOwner, next_actor: 'either' }
    expect(isMyTurn(swap, 'owner')).toBe(true)
    expect(isMyTurn(swap, 'buyer')).toBe(true)
  })

  test('an unknown action shows no line and no button', () => {
    renderTracker({ status: 'approved', next_actor: 'owner', next_action: 'something_new' }, 'owner')
    expect(screen.queryByTestId('swap-tracker-next')).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  test('a swap without next-step fields shows the steps and nothing else', () => {
    renderTracker({ status: 'approved' }, 'buyer')
    expect(screen.getByRole('list', { name: 'Swap progress' })).toBeInTheDocument()
    expect(screen.queryByTestId('swap-tracker-next')).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })
})

describe('how an ended swap ended', () => {
  test.each([
    ['completed', {}, 'Swap complete.'],
    ['rejected', {}, 'Declined by the owner.'],
    ['cancelled', {}, 'Cancelled.'],
    ['declined_at_pickup', { decline_reason: 'wrong_size' }, 'Declined at pickup. Reason: wrong size.'],
    ['declined_at_pickup', {}, 'Declined at pickup. Reason: not given.'],
    ['expired', {}, 'Expired, no pickup agreed.'],
  ])('%s says so, with no next step or button', (status, extra, text) => {
    const swap = ended(status, extra)
    renderTracker(swap, 'buyer', { onGotIt: jest.fn(), onOpenConversation: jest.fn() })
    expect(screen.getByTestId('swap-tracker-ended')).toHaveTextContent(text)
    expect(screen.queryByTestId('swap-tracker-next')).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(endedText(swap)).toBe(text)
  })

  test('an ended swap ignores stale next-step fields', () => {
    renderTracker({ ...confirm, status: 'completed' }, 'buyer', { onGotIt: jest.fn() })
    expect(screen.queryByRole('button', { name: 'Got it' })).not.toBeInTheDocument()
  })
})

describe('the button for the next action', () => {
  test('the owner approves or rejects with the handlers given', async () => {
    const onApprove = jest.fn()
    const onReject = jest.fn()
    renderTracker(pending, 'owner', { onApprove, onReject })
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(onApprove).toHaveBeenCalledTimes(1)
    expect(onReject).toHaveBeenCalledTimes(1)
  })

  test('the buyer never gets Approve, even if told it is their turn', () => {
    renderTracker({ ...pending, next_actor: 'buyer' }, 'buyer', { onApprove: jest.fn() })
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
  })

  test.each([
    [suggest, 'owner', 'Suggest pickup'],
    [suggest, 'buyer', 'Suggest pickup'],
    [respondOwner, 'owner', 'Answer suggestion'],
  ])('%o as %s opens the conversation', async (swap, role, name) => {
    const onOpenConversation = jest.fn()
    renderTracker(swap, role, { onOpenConversation })
    await userEvent.click(screen.getByRole('button', { name }))
    expect(onOpenConversation).toHaveBeenCalledTimes(1)
  })

  test('the button is disabled while the conversation opens', () => {
    renderTracker(suggest, 'buyer', { onOpenConversation: jest.fn(), openingConversation: true })
    expect(screen.getByRole('button', { name: 'Suggest pickup' })).toBeDisabled()
  })

  test('the buyer gets Got it and Doesn\'t match once a pickup is agreed', async () => {
    const onGotIt = jest.fn()
    const onDoesntMatch = jest.fn()
    renderTracker(confirm, 'buyer', { onGotIt, onDoesntMatch })
    await userEvent.click(screen.getByRole('button', { name: 'Got it' }))
    await userEvent.click(screen.getByRole('button', { name: "Doesn't match" }))
    expect(onGotIt).toHaveBeenCalledTimes(1)
    expect(onDoesntMatch).toHaveBeenCalledTimes(1)
  })

  test.each([
    [pending, 'buyer'],
    [respondOwner, 'buyer'],
    [confirm, 'owner'],
  ])('no button when it is the other person\'s turn (%o as %s)', (swap, role) => {
    renderTracker(swap, role, {
      onApprove: jest.fn(),
      onReject: jest.fn(),
      onOpenConversation: jest.fn(),
      onGotIt: jest.fn(),
      onDoesntMatch: jest.fn(),
    })
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  test('a click on a button does not reach the card behind it', async () => {
    const onCard = jest.fn()
    render(
      <div onClick={onCard}>
        <SwapTracker swap={pending} viewerRole="owner" otherName="Bob" onApprove={jest.fn()} />
      </div>
    )
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    expect(onCard).not.toHaveBeenCalled()
  })
})

describe('details above the line', () => {
  test('sit between the steps and the line', () => {
    render(
      <SwapTracker
        swap={confirm}
        viewerRole="owner"
        otherName="Bob"
        details={<p data-testid="detail">Pickup time passed</p>}
      />
    )
    const tracker = screen.getByTestId('swap-tracker')
    const order = Array.from(tracker.querySelectorAll('[data-testid]')).map((n) => n.dataset.testid)
    expect(order).toEqual(['detail', 'swap-tracker-next'])
  })
})

describe('CompactSwapTracker', () => {
  test('one line with the current step and whose turn it is', () => {
    render(<CompactSwapTracker swap={respondOwner} viewerRole="buyer" otherName="Bob" />)
    const line = screen.getByTestId('swap-tracker-compact')
    expect(line).toHaveTextContent('Approved')
    expect(line).toHaveTextContent('step 2 of 4')
    expect(line).toHaveTextContent('Waiting on Bob to answer your pickup suggestion.')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  test('says Pickup time passed when the pickup is overdue', () => {
    render(<CompactSwapTracker swap={{ ...confirm, overdue: true }} viewerRole="buyer" otherName="Bob" />)
    expect(screen.getByTestId('swap-tracker-compact')).toHaveTextContent('Pickup time passed')
  })

  test('has no overdue text otherwise', () => {
    render(<CompactSwapTracker swap={confirm} viewerRole="buyer" otherName="Bob" />)
    expect(screen.getByTestId('swap-tracker-compact')).not.toHaveTextContent('Pickup time passed')
  })

  test('points the buyer to My swaps, where Got it is, once it is their turn to confirm', () => {
    render(<CompactSwapTracker swap={confirm} viewerRole="buyer" otherName="Alice" />)
    const link = screen.getByRole('link', { name: 'Open My swaps' })
    expect(link).toHaveAttribute('href', '/profile?tab=swap-requests')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  test('the owner, waiting on the buyer, gets no link', () => {
    render(<CompactSwapTracker swap={confirm} viewerRole="owner" otherName="Bob" />)
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })

  test('no link while a pickup is still being agreed', () => {
    render(<CompactSwapTracker swap={respondOwner} viewerRole="owner" otherName="Bob" />)
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })
})
