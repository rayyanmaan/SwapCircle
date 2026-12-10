import React from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import NotificationCenter from './NotificationCenter'

const push = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push }) }))

const notifications = [
  {
    id: 'n1',
    event_type: 'pickup_suggested',
    conversation_id: 'conv_9',
    message: 'Bob suggested a pickup for Olive jacket: Thu 14 Jan, 2:00 PM, Library entrance.',
    read: false,
  },
  {
    id: 'n3',
    event_type: 'pickup_reminder',
    conversation_id: 'conv_7',
    message: 'Pickup in 1 hour at Library entrance with Bob.',
    read: false,
  },
  {
    id: 'n4',
    event_type: 'size_update_needed',
    item_id: 'item_5',
    message: 'Please update the size on Straight-leg jeans so buyers can find it.',
    read: false,
  },
  {
    id: 'n5',
    event_type: 'review_prompt',
    request_id: 'req_42',
    message: 'How was your swap with Alice?',
    read: false,
  },
  {
    id: 'n2',
    event_type: 'swap_expired',
    message: 'Your swap for "Olive jacket" expired because no pickup was agreed.',
    read: false,
  },
]

jest.mock('@/contexts/NotificationContext', () => ({
  useNotifications: () => ({
    notifications,
    unreadCount: 2,
    markAsRead: jest.fn(),
    markAllAsRead: jest.fn(),
    clearNotification: jest.fn(),
  }),
}))

describe('NotificationCenter', () => {
  afterEach(() => push.mockClear())

  test('a review prompt opens History with that swap\'s review prompt', async () => {
    render(<NotificationCenter />)
    await userEvent.click(screen.getByRole('button', { name: /notifications/i }))
    await userEvent.click(screen.getByText('How was your swap with Alice?'))
    expect(push).toHaveBeenCalledWith('/profile?tab=history&review=req_42')
  })

  test('a pickup notification opens its conversation', async () => {
    render(<NotificationCenter />)
    await userEvent.click(screen.getByRole('button', { name: /notifications/i }))
    await userEvent.click(screen.getByText(/suggested a pickup/))
    expect(push).toHaveBeenCalledWith('/messages/conv_9')
  })

  test('a pickup reminder opens its conversation', async () => {
    render(<NotificationCenter />)
    await userEvent.click(screen.getByRole('button', { name: /notifications/i }))
    await userEvent.click(screen.getByText(/Pickup in 1 hour/))
    expect(push).toHaveBeenCalledWith('/messages/conv_7')
  })

  test('a size update notice opens the item edit page', async () => {
    render(<NotificationCenter />)
    await userEvent.click(screen.getByRole('button', { name: /notifications/i }))
    await userEvent.click(screen.getByText(/Please update the size/))
    expect(push).toHaveBeenCalledWith('/product/item_5/edit')
  })

  test('other swap notifications still open the profile tab', async () => {
    render(<NotificationCenter />)
    await userEvent.click(screen.getByRole('button', { name: /notifications/i }))
    await userEvent.click(screen.getByText(/expired because no pickup/))
    expect(push).toHaveBeenCalledWith('/profile?tab=history')
  })
})
