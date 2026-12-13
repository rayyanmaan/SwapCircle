import React from 'react'
import { screen, waitFor, within } from '@testing-library/react'
import { renderWithProviders } from '@/test-utils/renderWithProviders'
import MessagesInbox from './MessagesInbox'

jest.mock('@/services/api')

const bob = { id: 'owner_1', username: 'bob', full_name: 'Bob Patel', profile_pic: null }

function conversation(overrides = {}) {
  return {
    id: 'conv_1',
    item: { id: 'item_1', title: 'Olive jacket', image: null },
    other_user: bob,
    role: 'buyer',
    last_message_at: new Date().toISOString(),
    last_message_preview: 'Is it still available?',
    unread_count: 0,
    ...overrides,
  }
}

async function renderInbox(data) {
  const { conversationsAPI } = require('@/services/api')
  conversationsAPI.list.mockResolvedValue(data)
  renderWithProviders(<MessagesInbox />)
  await waitFor(() => expect(screen.queryByText('Loading messages...')).not.toBeInTheDocument())
  return conversationsAPI
}

describe('MessagesInbox', () => {
  afterEach(() => jest.clearAllMocks())

  test('shows the title and the empty state', async () => {
    await renderInbox([])
    expect(screen.getByRole('heading', { name: 'Messages' })).toBeInTheDocument()
    expect(
      screen.getByText('No messages yet. Ask an owner about an item to start a chat.')
    ).toBeInTheDocument()
  })

  test('each row shows the item, the other person, the last message and links to the chat', async () => {
    await renderInbox([conversation()])
    const link = screen.getByRole('link', { name: /Olive jacket/ })
    expect(link).toHaveAttribute('href', '/messages/conv_1')
    expect(within(link).getByText('Bob Patel')).toBeInTheDocument()
    expect(within(link).getByText('Is it still available?')).toBeInTheDocument()
    expect(within(link).queryByText('Unread')).not.toBeInTheDocument()
  })

  test('keeps the order the server gives (newest first) and marks unread rows', async () => {
    await renderInbox([
      conversation({ id: 'c2', item: { id: 'i2', title: 'Denim skirt' }, unread_count: 2 }),
      conversation({ id: 'c1' }),
    ])
    const links = screen.getAllByRole('link')
    expect(links.map((l) => l.getAttribute('href'))).toEqual(['/messages/c2', '/messages/c1'])
    expect(within(links[0]).getByText('Unread')).toBeInTheDocument()
    expect(within(links[1]).queryByText('Unread')).not.toBeInTheDocument()
  })

  test('a deleted item says it is no longer listed', async () => {
    await renderInbox([conversation({ item: null })])
    expect(screen.getByText('This item is no longer listed.')).toBeInTheDocument()
  })

  test('message previews are shown as text, never as HTML', async () => {
    const { container } = { container: document.body }
    await renderInbox([conversation({ last_message_preview: '<b>bold</b>' })])
    expect(screen.getByText('<b>bold</b>')).toBeInTheDocument()
    expect(container.querySelector('b')).toBeNull()
  })

  test('shows an error if the inbox cannot load', async () => {
    const { conversationsAPI } = require('@/services/api')
    conversationsAPI.list.mockRejectedValueOnce(new Error('Server down'))
    renderWithProviders(<MessagesInbox />)
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Server down'))
  })
})
