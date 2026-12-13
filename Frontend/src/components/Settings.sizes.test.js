import React from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Settings from './Settings'

jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn() }) }))
const mockGetUser = jest.fn()
jest.mock('@/services/api', () => ({
  userAPI: { getUser: (...args) => mockGetUser(...args) },
  itemsAPI: { searchUniversities: jest.fn(async () => []) },
}))

const patchCurrentUser = jest.fn(async (updates) => ({ id: 'me', username: 'alice', ...updates }))
const mockAuth = {
  user: { id: 'me' },
  isAuthenticated: true,
  setDevTier: jest.fn(),
  patchCurrentUser: (...args) => patchCurrentUser(...args),
}
jest.mock('@/contexts/AuthContext', () => ({ useAuth: () => mockAuth }))

async function renderSettings(sizes) {
  mockGetUser.mockResolvedValue({
    id: 'me',
    username: 'alice',
    full_name: 'Alice',
    email: 'alice@example.com',
    sizes,
  })
  render(<Settings />)
  return within(await screen.findByTestId('my-sizes-settings'))
}

describe('Settings My sizes', () => {
  afterEach(() => jest.clearAllMocks())

  test('shows the section with help text and one choice each', async () => {
    const section = await renderSettings(null)
    expect(section.getByText('My sizes')).toBeInTheDocument()
    expect(section.getByText('Used for the My sizes filter in browse.')).toBeInTheDocument()
    expect(section.getByLabelText('Tops')).toHaveValue('')
    expect(section.getByLabelText('Bottoms')).toHaveValue('')
    expect(section.getByLabelText('Shoes')).toHaveValue('')
    expect(within(section.getByLabelText('Shoes')).getByRole('option', { name: 'EU 47' })).toBeInTheDocument()
  })

  test('loads the saved sizes', async () => {
    const section = await renderSettings({ tops: 'M', bottoms: null, shoes: 'EU 39' })
    expect(section.getByLabelText('Tops')).toHaveValue('M')
    expect(section.getByLabelText('Bottoms')).toHaveValue('')
    expect(section.getByLabelText('Shoes')).toHaveValue('EU 39')
  })

  test('saves the chosen sizes, leaving empty ones empty', async () => {
    await renderSettings(null)
    const section = () => within(screen.getByTestId('my-sizes-settings'))
    await userEvent.selectOptions(section().getByLabelText('Tops'), 'S')
    await userEvent.selectOptions(section().getByLabelText('Shoes'), 'EU 44')
    await userEvent.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() => expect(patchCurrentUser).toHaveBeenCalled())
    expect(patchCurrentUser.mock.calls[0][0].sizes).toEqual({ tops: 'S', bottoms: null, shoes: 'EU 44' })
  })
})
