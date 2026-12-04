import React from 'react'
import { renderWithProviders } from '@/test-utils/renderWithProviders'
// Mock NotificationCenter to avoid needing NotificationProvider in tests
jest.mock('./NotificationCenter', () => () => <div data-testid="notification-center" />)
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

jest.mock('@/services/api')
// Mock router before Header import so useRouter is available in tests
const pushMock = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: pushMock }) }))
import Header from './Header'

describe('Header', () => {
  beforeEach(() => {
    // Clear mocks but keep manual mock implementations provided in __mocks__/
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('shows Log In and Sign Up when unauthenticated', async () => {
    renderWithProviders(<Header />)
    await waitFor(() => expect(screen.getByText('Log In')).toBeInTheDocument())
    expect(screen.getByText('Sign Up')).toBeInTheDocument()
    // Browse link should be visible to all users
    expect(screen.getByText('Browse')).toBeInTheDocument()
  })

  test('shows credits and logout when authenticated', async () => {
    // prepare localStorage so AuthProvider thinks user is logged in
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1', username: 'tester', credits: 5 }))
    renderWithProviders(<Header />)
    // Wait for auth init and check that we show credits (number + 'credits')
    await waitFor(() => expect(screen.getByText(/\d+\s*credits/)).toBeInTheDocument())

    // Open logout confirmation modal
    await userEvent.click(screen.getByLabelText('Logout'))

    // Confirm logout and ensure redirect
    const confirmTitle = await screen.findByText('Confirm Logout')
    const modalCard = confirmTitle.closest('div')
    const logoutButton = within(modalCard).getByRole('button', { name: /^Logout$/i })
    await userEvent.click(logoutButton)
    expect(pushMock).toHaveBeenCalledWith('/')
  })
})

describe('Header messages link', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('signed-in users get a Messages link', async () => {
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1', username: 'tester', credits: 5 }))
    renderWithProviders(<Header />)
    const link = await screen.findByRole('link', { name: /^Messages/ })
    expect(link).toHaveAttribute('href', '/messages')
  })

  test('signed-out visitors do not see Messages', async () => {
    renderWithProviders(<Header />)
    await waitFor(() => expect(screen.getByText('Log In')).toBeInTheDocument())
    expect(screen.queryByRole('link', { name: /^Messages/ })).not.toBeInTheDocument()
  })
})

describe('Header unread messages count', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('shows how many conversations are unread', async () => {
    const { NotificationProvider } = require('@/contexts/NotificationContext')
    const { conversationsAPI } = require('@/services/api')
    conversationsAPI.getUnreadCount.mockResolvedValue({ count: 3 })
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1', username: 'tester', credits: 5 }))

    renderWithProviders(
      <NotificationProvider>
        <Header />
      </NotificationProvider>
    )

    const link = await screen.findByRole('link', { name: 'Messages (3 unread)' })
    expect(link).toHaveTextContent('3')
  })
})
