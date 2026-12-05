import React from 'react'
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '@/test-utils/renderWithProviders'
import ConversationView from './ConversationView'

jest.mock('@/services/api')

// The signed-in test user is user_1 (see services/__mocks__/api.js)
const bob = { id: 'owner_1', username: 'bob', full_name: 'Bob Patel' }

const conversation = {
  id: 'conv_1',
  item: { id: 'item_1', title: 'Olive jacket', image: null },
  other_user: bob,
  role: 'buyer',
  unread_count: 1,
}

const msg = (id, sender_id, body, created_at) => ({
  id,
  conversation_id: 'conv_1',
  sender_id,
  type: 'text',
  body,
  created_at,
})

async function renderChat({ conv = conversation, messages = [] } = {}) {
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

describe('ConversationView', () => {
  afterEach(() => {
    jest.clearAllMocks()
    jest.useRealTimers()
    localStorage.clear()
  })

  test('shows the other person, the item and the messages oldest to newest', async () => {
    await renderChat({
      messages: [
        msg('m1', 'user_1', 'Is it still available?', '2026-12-12T10:00:00.000000'),
        msg('m2', 'owner_1', 'Yes it is', '2026-12-12T10:01:00.000000'),
      ],
    })
    expect(screen.getByRole('heading', { name: 'Bob Patel' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Olive jacket' })).toHaveAttribute(
      'href',
      '/product/item_1'
    )
    const items = within(screen.getByRole('list', { name: 'Messages' })).getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('Is it still available?')
    expect(items[1]).toHaveTextContent('Yes it is')
  })

  test('opening the conversation marks it read up to the newest message shown', async () => {
    const api = await renderChat({
      messages: [
        msg('m1', 'owner_1', 'Hello', '2026-12-12T10:00:00.000000'),
        msg('m2', 'owner_1', 'Still there?', '2026-12-12T10:02:00.000000'),
      ],
    })
    await waitFor(() =>
      expect(api.conversationsAPI.markRead).toHaveBeenCalledWith(
        'conv_1',
        '2026-12-12T10:02:00.000000'
      )
    )
  })

  test('an empty conversation is not marked read', async () => {
    const api = await renderChat()
    expect(api.conversationsAPI.markRead).not.toHaveBeenCalled()
  })

  test('messages are rendered as text, never as HTML', async () => {
    await renderChat({
      messages: [msg('m1', 'owner_1', '<img src=x onerror="alert(1)">', '2026-12-12T10:00:00')],
    })
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeInTheDocument()
    expect(document.querySelector('img[src="x"]')).toBeNull()
  })

  test('typing and pressing Send sends the message and clears the box', async () => {
    const api = await renderChat()
    const box = screen.getByPlaceholderText('Write a message')
    const send = screen.getByRole('button', { name: 'Send' })
    expect(send).toBeDisabled()

    await userEvent.type(box, '  Can I pick it up tomorrow?  ')
    await userEvent.click(send)

    await waitFor(() =>
      expect(api.conversationsAPI.send).toHaveBeenCalledWith(
        'conv_1',
        'Can I pick it up tomorrow?',
        expect.any(String)
      )
    )
    expect(await screen.findByText('Can I pick it up tomorrow?')).toBeInTheDocument()
    expect(box).toHaveValue('')
  })

  test('Enter sends and Shift+Enter adds a new line', async () => {
    const api = await renderChat()
    const box = screen.getByPlaceholderText('Write a message')
    await userEvent.type(box, 'Line one{Shift>}{Enter}{/Shift}Line two')
    expect(api.conversationsAPI.send).not.toHaveBeenCalled()
    await userEvent.type(box, '{Enter}')
    await waitFor(() =>
      expect(api.conversationsAPI.send).toHaveBeenCalledWith(
        'conv_1',
        'Line one\nLine two',
        expect.any(String)
      )
    )
  })

  test('blank messages cannot be sent and the box stops at 1,000 characters', async () => {
    const api = await renderChat()
    const box = screen.getByPlaceholderText('Write a message')
    await userEvent.type(box, '   ')
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
    await userEvent.type(box, '{Enter}')
    expect(api.conversationsAPI.send).not.toHaveBeenCalled()
    expect(box).toHaveAttribute('maxLength', '1000')
  })

  test('a failed send keeps the text and shows the error', async () => {
    const api = await renderChat()
    api.conversationsAPI.send.mockRejectedValueOnce(new Error('Network down'))
    const box = screen.getByPlaceholderText('Write a message')
    await userEvent.type(box, 'Hello')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Network down'))
    expect(box).toHaveValue('Hello')
  })

  test('checks for new messages every 5 seconds while open', async () => {
    jest.useFakeTimers()
    const api = await renderChat({
      messages: [msg('m1', 'user_1', 'Hello', '2026-12-12T10:00:00.000000')],
    })
    api.conversationsAPI.markRead.mockClear()
    api.conversationsAPI.getMessages.mockResolvedValueOnce([
      msg('m2', 'owner_1', 'Hi there', '2026-12-12T10:00:05.000000'),
    ])

    await act(async () => {
      jest.advanceTimersByTime(5000)
    })

    expect(api.conversationsAPI.getMessages).toHaveBeenLastCalledWith(
      'conv_1',
      '2026-12-12T10:00:00.000000'
    )
    expect(await screen.findByText('Hi there')).toBeInTheDocument()
    // A new message from the other person is read straight away
    await waitFor(() => expect(api.conversationsAPI.markRead).toHaveBeenCalled())
  })

  test('a deleted item says it is no longer listed', async () => {
    await renderChat({ conv: { ...conversation, item: null } })
    expect(screen.getByText('This item is no longer listed.')).toBeInTheDocument()
  })

  test('Report opens the report form for the other person', async () => {
    await renderChat()
    await userEvent.click(screen.getByRole('button', { name: 'Report' }))
    expect(screen.getByText('Report User')).toBeInTheDocument()
  })

  test('a conversation you are not part of reads as not found', async () => {
    const api = require('@/services/api')
    api.conversationsAPI.get.mockRejectedValueOnce(new Error('conversation not found'))
    localStorage.setItem('token', 'fake-token')
    renderWithProviders(<ConversationView conversationId="conv_x" />)
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('This conversation could not be found.')
    )
    expect(screen.queryByPlaceholderText('Write a message')).not.toBeInTheDocument()
  })

  test('a message that arrives between checks is not skipped when you reply', async () => {
    jest.useFakeTimers()
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
    const api = await renderChat({
      messages: [msg('m1', 'owner_1', 'Hello', '2026-12-12T10:00:00.000000')],
    })
    // Bob's message (10:00:02) reaches the server but isn't fetched yet.
    // Alice replies at 10:00:03 before the next check.
    api.conversationsAPI.send.mockResolvedValueOnce(
      msg('m3', 'user_1', 'Hi Bob', '2026-12-12T10:00:03.000000')
    )
    await user.type(screen.getByPlaceholderText('Write a message'), 'Hi Bob{Enter}')
    expect(await screen.findByText('Hi Bob')).toBeInTheDocument()

    api.conversationsAPI.getMessages.mockResolvedValueOnce([
      msg('m2', 'owner_1', 'Are you still keen?', '2026-12-12T10:00:02.000000'),
      msg('m3', 'user_1', 'Hi Bob', '2026-12-12T10:00:03.000000'),
    ])
    await act(async () => {
      jest.advanceTimersByTime(5000)
    })

    // The check still starts from the last fetched message, not the reply
    expect(api.conversationsAPI.getMessages).toHaveBeenLastCalledWith(
      'conv_1',
      '2026-12-12T10:00:00.000000'
    )
    expect(await screen.findByText('Are you still keen?')).toBeInTheDocument()
    const items = within(screen.getByRole('list', { name: 'Messages' }))
      .getAllByRole('listitem')
      .map((li) => li.textContent)
      .filter(Boolean)
    expect(items.filter((t) => t.includes('Hi Bob'))).toHaveLength(1)
    expect(items.findIndex((t) => t.includes('Are you still keen?'))).toBeLessThan(
      items.findIndex((t) => t.includes('Hi Bob'))
    )
  })

  test('retrying a failed send reuses its id, and a new message gets a new id', async () => {
    const api = await renderChat()
    api.conversationsAPI.send.mockRejectedValueOnce(new Error('Network down'))
    const box = screen.getByPlaceholderText('Write a message')
    const sendButton = screen.getByRole('button', { name: 'Send' })

    await userEvent.type(box, 'Hello')
    await userEvent.click(sendButton)
    await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument())
    await userEvent.click(sendButton)
    await waitFor(() => expect(api.conversationsAPI.send).toHaveBeenCalledTimes(2))

    const [first, second] = api.conversationsAPI.send.mock.calls
    expect(second[2]).toBe(first[2])

    await userEvent.type(box, 'Another one')
    await userEvent.click(sendButton)
    await waitFor(() => expect(api.conversationsAPI.send).toHaveBeenCalledTimes(3))
    expect(api.conversationsAPI.send.mock.calls[2][2]).not.toBe(first[2])
  })
})
