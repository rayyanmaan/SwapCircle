import React from 'react'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ProfileMenu, { initialsFor, MENU_ITEMS } from './ProfileMenu'

const user = { id: 'u1', username: 'tester', full_name: 'Test User', profile_pic: null }

function setup(props = {}) {
  const onLogout = jest.fn()
  const utils = render(
    <>
      <ProfileMenu user={user} unreadCount={0} onLogout={onLogout} {...props} />
      <button type="button">Elsewhere</button>
    </>
  )
  const button = screen.getByRole('button', { name: /account menu/i })
  return { ...utils, onLogout, button }
}

const menu = () => screen.getByRole('menu')
const items = () => within(menu()).getAllByRole('menuitem')

describe('ProfileMenu button', () => {
  test('is a square button with the initials when there is no photo', () => {
    const { button } = setup()
    expect(button).toHaveTextContent('TU')
    expect(button.className).toMatch(/rounded-none/)
    expect(button.querySelector('img')).toBeNull()
  })

  test('shows the profile photo when there is one', () => {
    const { button } = setup({ user: { ...user, profile_pic: '/static/images/me.jpg' } })
    const img = button.querySelector('img')
    expect(img).toHaveAttribute('src', expect.stringContaining('/static/images/me.jpg'))
    expect(img).toHaveAttribute('alt', '')
  })

  test('falls back to the initials if the photo fails to load', () => {
    const { button } = setup({ user: { ...user, profile_pic: '/static/images/gone.jpg' } })
    fireEvent.error(button.querySelector('img'))
    expect(screen.getByRole('button', { name: /account menu/i })).toHaveTextContent('TU')
  })

  test('has the menu button attributes, closed to start', () => {
    const { button } = setup()
    expect(button).toHaveAttribute('aria-haspopup', 'menu')
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  test('shows a small unread marker when there are unread messages', () => {
    const { button, rerender } = setup({ unreadCount: 3 })
    expect(within(button).getByTestId('profile-menu-unread')).toBeInTheDocument()
    expect(button).toHaveAccessibleName('Account menu, 3 unread messages')
    rerender(<ProfileMenu user={user} unreadCount={0} onLogout={() => {}} />)
    expect(screen.queryByTestId('profile-menu-unread')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /account menu/i })).toHaveAccessibleName('Account menu')
  })
})

describe('initialsFor', () => {
  test.each([
    [{ full_name: 'Test User' }, 'TU'],
    [{ full_name: 'alice' }, 'A'],
    [{ full_name: '  mary  jane watson ' }, 'MJ'],
    [{ full_name: '', username: 'bob' }, 'B'],
    [{ username: 'zed' }, 'Z'],
    [{}, '?'],
    [null, '?'],
  ])('%p -> %p', (u, initials) => {
    expect(initialsFor(u)).toBe(initials)
  })
})

describe('ProfileMenu items', () => {
  test('opens on click with the items in order, in the menu roles', async () => {
    const { button } = setup()
    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    expect(button).toHaveAttribute('aria-controls', menu().id)
    expect(items().map((i) => i.textContent)).toEqual([
      'My profile',
      'My swaps',
      'Messages',
      'Credits and membership',
      'Settings',
      'Log out',
    ])
  })

  test.each([
    ['My profile', '/profile'],
    ['My swaps', '/profile?tab=swap-requests'],
    ['Messages', '/messages'],
    ['Credits and membership', '/membership'],
    ['Settings', '/settings'],
  ])('%s goes to %s', async (name, href) => {
    const { button } = setup()
    await userEvent.click(button)
    expect(within(menu()).getByRole('menuitem', { name: new RegExp(`^${name}`) })).toHaveAttribute('href', href)
  })

  test('the items are labelled in uppercase', async () => {
    const { button } = setup()
    await userEvent.click(button)
    items().forEach((item) => expect(item.className).toMatch(/uppercase/))
  })

  test('Messages carries the unread count', async () => {
    const { button } = setup({ unreadCount: 3 })
    await userEvent.click(button)
    const messages = within(menu()).getByRole('menuitem', { name: 'Messages (3 unread)' })
    expect(messages).toHaveTextContent('3')
  })

  test('Messages shows no count with nothing unread, and 99+ past 99', async () => {
    const { button, rerender } = setup()
    await userEvent.click(button)
    expect(within(menu()).getByRole('menuitem', { name: 'Messages' })).toHaveTextContent(/^Messages$/)
    rerender(<ProfileMenu user={user} unreadCount={250} onLogout={() => {}} />)
    expect(within(menu()).getByRole('menuitem', { name: 'Messages (250 unread)' })).toHaveTextContent('99+')
  })

  test('picking a link closes the menu and returns focus to the button', async () => {
    const { button } = setup()
    await userEvent.click(button)
    await userEvent.click(within(menu()).getByRole('menuitem', { name: 'Settings' }))
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })

  test('Log out closes the menu and asks for the usual confirmation', async () => {
    const { button, onLogout } = setup()
    await userEvent.click(button)
    await userEvent.click(within(menu()).getByRole('menuitem', { name: 'Log out' }))
    expect(onLogout).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  test('the item list matches the PRD', () => {
    expect(MENU_ITEMS.map((i) => [i.label, i.href])).toEqual([
      ['My profile', '/profile'],
      ['My swaps', '/profile?tab=swap-requests'],
      ['Messages', '/messages'],
      ['Credits and membership', '/membership'],
      ['Settings', '/settings'],
    ])
  })
})

describe('ProfileMenu closing', () => {
  test('a second click on the button closes it', async () => {
    const { button } = setup()
    await userEvent.click(button)
    await userEvent.click(button)
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button).toHaveAttribute('aria-expanded', 'false')
  })

  test('Escape closes it and returns focus to the button', async () => {
    const { button } = setup()
    await userEvent.click(button)
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })

  test('a click outside closes it', async () => {
    const { button } = setup()
    await userEvent.click(button)
    await userEvent.click(screen.getByRole('button', { name: 'Elsewhere' }))
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    // Focus stays where the person clicked.
    expect(screen.getByRole('button', { name: 'Elsewhere' })).toHaveFocus()
  })

  test('a click on a blank area outside closes it and keeps focus on the button', async () => {
    const { button } = setup()
    await userEvent.click(button)
    expect(items()[0]).toHaveFocus()
    fireEvent.mouseDown(document.body)
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })

  test('a click on plain text outside also keeps focus on the button', async () => {
    const onLogout = jest.fn()
    render(
      <>
        <ProfileMenu user={user} onLogout={onLogout} />
        <p>Some text</p>
      </>
    )
    const button = screen.getByRole('button', { name: /account menu/i })
    await userEvent.click(button)
    await userEvent.click(screen.getByText('Some text'))
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })

  test('a click on a disabled button outside puts focus back on the button', async () => {
    render(
      <>
        <ProfileMenu user={user} onLogout={() => {}} />
        <button type="button" disabled aria-label="Unavailable">
          <svg data-testid="disabled-icon" />
        </button>
      </>
    )
    const button = screen.getByRole('button', { name: /account menu/i })
    await userEvent.click(button)
    fireEvent.mouseDown(screen.getByTestId('disabled-icon'))
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })

  test('a click on an icon inside an enabled button outside keeps focus on that button', async () => {
    render(
      <>
        <ProfileMenu user={user} onLogout={() => {}} />
        <button type="button" aria-label="Outside">
          <svg data-testid="enabled-icon" />
        </button>
      </>
    )
    await userEvent.click(screen.getByRole('button', { name: /account menu/i }))
    await userEvent.click(screen.getByTestId('enabled-icon'))
    expect(screen.getByRole('button', { name: 'Outside' })).toHaveFocus()
  })

  test('a click on a label outside lets focus go to its field', async () => {
    render(
      <>
        <ProfileMenu user={user} onLogout={() => {}} />
        <label htmlFor="outside-field">Search</label>
        <input id="outside-field" />
      </>
    )
    await userEvent.click(screen.getByRole('button', { name: /account menu/i }))
    await userEvent.click(screen.getByText('Search'))
    expect(screen.getByRole('textbox')).toHaveFocus()
  })

  test('the focus fallback is cancelled when the menu goes away', async () => {
    jest.useFakeTimers()
    try {
      const user2 = userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
      const { button, unmount } = setup()
      await user2.click(button)
      fireEvent.mouseDown(document.body)
      const focusSpy = jest.spyOn(HTMLElement.prototype, 'focus')
      unmount()
      jest.runOnlyPendingTimers()
      expect(focusSpy).not.toHaveBeenCalled()
      focusSpy.mockRestore()
    } finally {
      jest.useRealTimers()
    }
  })

  test('reopening the menu cancels a pending focus fallback', async () => {
    jest.useFakeTimers()
    try {
      const user2 = userEvent.setup({ advanceTimers: jest.advanceTimersByTime })
      const { button } = setup()
      await user2.click(button)
      fireEvent.mouseDown(document.body)
      fireEvent.click(button)
      expect(items()[0]).toHaveFocus()
      const focusSpy = jest.spyOn(button, 'focus')
      jest.runOnlyPendingTimers()
      expect(focusSpy).not.toHaveBeenCalled()
      expect(items()[0]).toHaveFocus()
      focusSpy.mockRestore()
    } finally {
      jest.useRealTimers()
    }
  })

  test('a click inside the menu, between items, keeps it open', async () => {
    const { button } = setup()
    await userEvent.click(button)
    await userEvent.click(menu())
    expect(menu()).toBeInTheDocument()
  })

  test('Tab closes it and moves on', async () => {
    const { button } = setup()
    await userEvent.click(button)
    await userEvent.tab()
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })
})

describe('ProfileMenu keyboard only', () => {
  test('Enter opens it with focus on the first item', async () => {
    setup()
    await userEvent.tab()
    await userEvent.keyboard('{Enter}')
    expect(items()[0]).toHaveFocus()
  })

  test('Space opens it with focus on the first item', async () => {
    setup()
    await userEvent.tab()
    await userEvent.keyboard(' ')
    expect(menu()).toBeInTheDocument()
    expect(items()[0]).toHaveFocus()
  })

  test('ArrowDown on the button opens it on the first item, ArrowUp on the last', async () => {
    const { button } = setup()
    button.focus()
    await userEvent.keyboard('{ArrowDown}')
    expect(items()[0]).toHaveFocus()
    await userEvent.keyboard('{Escape}')
    await userEvent.keyboard('{ArrowUp}')
    expect(items()[5]).toHaveFocus()
  })

  test('the arrow keys move between items and wrap', async () => {
    setup()
    await userEvent.tab()
    await userEvent.keyboard('{Enter}')
    await userEvent.keyboard('{ArrowDown}')
    expect(items()[1]).toHaveFocus()
    await userEvent.keyboard('{ArrowUp}{ArrowUp}')
    expect(items()[5]).toHaveFocus()
    await userEvent.keyboard('{ArrowDown}')
    expect(items()[0]).toHaveFocus()
  })

  test('Home and End jump to the first and last items', async () => {
    setup()
    await userEvent.tab()
    await userEvent.keyboard('{Enter}{End}')
    expect(items()[5]).toHaveFocus()
    await userEvent.keyboard('{Home}')
    expect(items()[0]).toHaveFocus()
  })

  test('no item is in the page tab order; the arrow keys move focus', async () => {
    setup()
    await userEvent.tab()
    await userEvent.keyboard('{Enter}{ArrowDown}')
    expect(items().map((i) => i.getAttribute('tabindex'))).toEqual(['-1', '-1', '-1', '-1', '-1', '-1'])
    expect(items()[1]).toHaveFocus()
  })

  test('Enter on a link picks it, closes the menu and returns focus', async () => {
    const { button } = setup()
    await userEvent.tab()
    await userEvent.keyboard('{Enter}{ArrowDown}')
    expect(items()[1]).toHaveTextContent('My swaps')
    await userEvent.keyboard('{Enter}')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(button).toHaveFocus()
  })

  test('Enter or Space on Log out asks to log out', async () => {
    const { onLogout } = setup()
    await userEvent.tab()
    await userEvent.keyboard('{Enter}{End}{Enter}')
    expect(onLogout).toHaveBeenCalledTimes(1)
    await userEvent.keyboard('{Enter}{End} ')
    expect(onLogout).toHaveBeenCalledTimes(2)
  })
})

describe('ProfileMenu on small screens', () => {
  test('the menu spans the full width under the header, and sits under the button from md up', async () => {
    const { button } = setup()
    await userEvent.click(button)
    const cls = menu().className
    expect(cls).toMatch(/\bfixed\b/)
    expect(cls).toMatch(/\binset-x-0\b/)
    expect(cls).toMatch(/\bmd:absolute\b/)
    expect(cls).toMatch(/\bmd:w-64\b/)
  })

  test('on a short screen the menu stops at the bottom of the screen and scrolls', async () => {
    const { button } = setup()
    await userEvent.click(button)
    const cls = menu().className
    expect(cls).toContain('max-h-[calc(100dvh-var(--menu-top))]')
    expect(cls).toMatch(/\boverflow-y-auto\b/)
  })
})
