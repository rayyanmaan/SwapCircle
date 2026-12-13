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

  test('shows credits and logs out from the account menu, with the usual confirmation', async () => {
    // prepare localStorage so AuthProvider thinks user is logged in
    localStorage.setItem('token', 'fake-token')
    localStorage.setItem('user', JSON.stringify({ id: 'user_1', username: 'tester', credits: 5 }))
    renderWithProviders(<Header />)
    // Wait for auth init and check that we show credits (number + 'credits')
    await waitFor(() => expect(screen.getByText(/\d+\s*credits/)).toBeInTheDocument())

    // Open the account menu, then Log out
    await userEvent.click(screen.getByRole('button', { name: /^Account menu/ }))
    await userEvent.click(within(screen.getByRole('menu')).getByRole('menuitem', { name: 'Log out' }))

    // Confirm logout and ensure redirect
    const confirmTitle = await screen.findByText('Confirm Logout')
    const modalCard = confirmTitle.closest('div')
    const logoutButton = within(modalCard).getByRole('button', { name: /^Logout$/i })
    await userEvent.click(logoutButton)
    expect(pushMock).toHaveBeenCalledWith('/')
  })
})

const signIn = () => {
  localStorage.setItem('token', 'fake-token')
  localStorage.setItem('user', JSON.stringify({ id: 'user_1', username: 'tester', credits: 5 }))
}

const openMenu = async () => {
  await userEvent.click(await screen.findByRole('button', { name: /^Account menu/ }))
  return screen.getByRole('menu')
}

describe('Header account menu', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('replaces the Profile link, the Logout button and the Messages link', async () => {
    signIn()
    renderWithProviders(<Header />)
    const button = await screen.findByRole('button', { name: /^Account menu/ })
    expect(button).toHaveAttribute('aria-haspopup', 'menu')
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('link', { name: /^Profile$/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^Messages/ })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Logout')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Logout$/ })).not.toBeInTheDocument()
  })

  test('there is one account button, with the initials when there is no photo', async () => {
    signIn()
    renderWithProviders(<Header />)
    const buttons = await screen.findAllByRole('button', { name: /^Account menu/ })
    expect(buttons).toHaveLength(1)
    expect(buttons[0]).toHaveTextContent('TU')
  })

  test.each([
    ['My profile', '/profile'],
    ['My swaps', '/profile?tab=swap-requests'],
    ['Messages', '/messages'],
    ['Credits and membership', '/membership'],
    ['Settings', '/settings'],
  ])('%s goes to %s', async (name, href) => {
    signIn()
    renderWithProviders(<Header />)
    const menu = await openMenu()
    expect(within(menu).getByRole('menuitem', { name: new RegExp(`^${name}`) })).toHaveAttribute('href', href)
  })

  test('Escape closes the menu and focus goes back to the button', async () => {
    signIn()
    renderWithProviders(<Header />)
    await openMenu()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Account menu/ })).toHaveFocus()
  })

  test('a click elsewhere in the header closes the menu', async () => {
    signIn()
    renderWithProviders(<Header />)
    await openMenu()
    await userEvent.click(screen.getAllByText('Browse')[0])
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  test('the credits chip sits next to the photo and links to membership', async () => {
    signIn()
    renderWithProviders(<Header />)
    const chip = (await screen.findByText(/\d+\s*credits/)).closest('a')
    expect(chip).toHaveAttribute('href', '/membership')
    const button = screen.getByRole('button', { name: /^Account menu/ })
    // The chip is the last thing before the account menu.
    expect(chip.parentElement.lastElementChild).toBe(chip)
    expect(chip.parentElement.nextElementSibling).toContainElement(button)
  })

  test('List Item stays its own button', async () => {
    signIn()
    renderWithProviders(<Header />)
    await screen.findByRole('button', { name: /^Account menu/ })
    const listItem = screen.getAllByRole('link', { name: 'List Item' })[0]
    expect(listItem).toHaveAttribute('href', '/upload')
    expect(screen.getByRole('button', { name: /^Account menu/ })).not.toContainElement(listItem)
  })

  test('the mobile menu no longer repeats Messages, Profile or Logout', async () => {
    signIn()
    renderWithProviders(<Header />)
    await userEvent.click(await screen.findByRole('button', { name: 'Toggle menu' }))
    expect(screen.queryByRole('link', { name: /^Messages/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^Profile$/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Logout$/ })).not.toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'List Item' }).length).toBeGreaterThan(0)
  })

  test('opening the account menu closes the mobile menu', async () => {
    signIn()
    renderWithProviders(<Header />)
    await userEvent.click(await screen.findByRole('button', { name: 'Toggle menu' }))
    expect(screen.getByText('How it works', { selector: 'button.text-left' })).toBeInTheDocument()
    await openMenu()
    expect(screen.queryByText('How it works', { selector: 'button.text-left' })).not.toBeInTheDocument()
    expect(screen.getByRole('menu')).toBeInTheDocument()
  })

  test('signed-out visitors see Log In and Sign Up, and no account menu', async () => {
    renderWithProviders(<Header />)
    await waitFor(() => expect(screen.getByText('Log In')).toBeInTheDocument())
    expect(screen.getByText('Sign Up')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Account menu/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^Messages/ })).not.toBeInTheDocument()
  })
})

describe('Header account menu with the keyboard only', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('Enter opens it, the arrows reach Log out, and Enter asks to log out', async () => {
    signIn()
    renderWithProviders(<Header />)
    const button = await screen.findByRole('button', { name: /^Account menu/ })
    button.focus()
    await userEvent.keyboard('{Enter}')
    const items = within(screen.getByRole('menu')).getAllByRole('menuitem')
    expect(items[0]).toHaveFocus()
    await userEvent.keyboard('{ArrowUp}')
    expect(items[items.length - 1]).toHaveFocus()
    await userEvent.keyboard('{Enter}')
    expect(await screen.findByText('Confirm Logout')).toBeInTheDocument()
  })

  test('Space opens it and Escape closes it back to the button', async () => {
    signIn()
    renderWithProviders(<Header />)
    const button = await screen.findByRole('button', { name: /^Account menu/ })
    button.focus()
    await userEvent.keyboard(' ')
    expect(screen.getByRole('menu')).toBeInTheDocument()
    await userEvent.keyboard('{ArrowDown}{ArrowDown}')
    expect(within(screen.getByRole('menu')).getByRole('menuitem', { name: /^Messages/ })).toHaveFocus()
    await userEvent.keyboard('{Escape}')
    expect(button).toHaveFocus()
    expect(button).toHaveAttribute('aria-expanded', 'false')
  })
})

describe('Header unread messages count', () => {
  afterEach(() => {
    jest.clearAllMocks()
    localStorage.clear()
  })

  test('the photo button marks unread messages and the menu shows how many', async () => {
    const { NotificationProvider } = require('@/contexts/NotificationContext')
    const { conversationsAPI } = require('@/services/api')
    conversationsAPI.getUnreadCount.mockResolvedValue({ count: 3 })
    signIn()

    renderWithProviders(
      <NotificationProvider>
        <Header />
      </NotificationProvider>
    )

    const button = await screen.findByRole('button', { name: 'Account menu, 3 unread messages' })
    expect(within(button).getByTestId('profile-menu-unread')).toBeInTheDocument()
    await userEvent.click(button)
    const messages = within(screen.getByRole('menu')).getByRole('menuitem', { name: 'Messages (3 unread)' })
    expect(messages).toHaveTextContent('3')
  })

  test('no marker with nothing unread', async () => {
    const { NotificationProvider } = require('@/contexts/NotificationContext')
    const { conversationsAPI } = require('@/services/api')
    conversationsAPI.getUnreadCount.mockResolvedValue({ count: 0 })
    signIn()

    renderWithProviders(
      <NotificationProvider>
        <Header />
      </NotificationProvider>
    )

    const button = await screen.findByRole('button', { name: 'Account menu' })
    expect(within(button).queryByTestId('profile-menu-unread')).not.toBeInTheDocument()
  })
})
