import React from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import UploadForm from './UploadForm'
import EditItemForm from './EditItemForm'

jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), back: jest.fn() }) }))
jest.mock('@/services/api')
jest.mock('@/contexts/AuthContext', () => ({
  useAuth: () => ({
    isAuthenticated: true,
    refreshUser: jest.fn(),
    user: { id: 'u1', membership_tier: 'swapper', campus: 'SF', university: 'Minerva' },
  }),
}))

const optionValues = (select) =>
  within(select).getAllByRole('option').map((o) => o.value).filter(Boolean)

describe('UploadForm size dropdown', () => {
  test('waits for a category, then lists that category’s sizes', async () => {
    render(<UploadForm />)
    const size = screen.getByLabelText(/^Size/)
    expect(size.tagName).toBe('SELECT')
    expect(size).toBeDisabled()
    expect(optionValues(size)).toEqual([])

    await userEvent.selectOptions(screen.getByLabelText(/^Category/), 'Shoes')
    expect(size).toBeEnabled()
    expect(optionValues(size)[0]).toBe('EU 35')
    expect(optionValues(size)).toContain('EU 47')
    expect(optionValues(size)).not.toContain('M')
  })

  test('changing the category clears the size', async () => {
    render(<UploadForm />)
    await userEvent.selectOptions(screen.getByLabelText(/^Category/), 'Tops')
    await userEvent.selectOptions(screen.getByLabelText(/^Size/), 'M')
    expect(screen.getByLabelText(/^Size/)).toHaveValue('M')

    await userEvent.selectOptions(screen.getByLabelText(/^Category/), 'Accessories')
    expect(screen.getByLabelText(/^Size/)).toHaveValue('')
    expect(optionValues(screen.getByLabelText(/^Size/))).toEqual(['One size'])
  })
})

describe('EditItemForm size dropdown', () => {
  const item = (overrides) => ({
    id: 'item_1',
    title: 'Straight-leg jeans',
    description: 'Blue',
    category: 'Bottoms',
    size: 'L',
    condition: 'Good',
    location: 'Berlin',
    credits: 2,
    images: [{ id: 'img1', url: '/static/images/a.jpg' }],
    ...overrides,
  })

  test('keeps a listed size', () => {
    render(<EditItemForm itemId="item_1" initialItem={item()} />)
    expect(screen.getByLabelText(/^Size/)).toHaveValue('L')
    expect(screen.queryByTestId('previous-size')).not.toBeInTheDocument()
  })

  test('an item set to Other must pick a size from the list', () => {
    render(<EditItemForm itemId="item_1" initialItem={item({ size: 'Other' })} />)
    expect(screen.getByLabelText(/^Size/)).toHaveValue('')
    expect(screen.getByTestId('previous-size')).toHaveTextContent(
      'Please pick a size from the list so buyers can find this item.'
    )
  })

  test('an old free-text size is shown and must be picked again', async () => {
    render(<EditItemForm itemId="item_1" initialItem={item({ size: '32' })} />)
    expect(screen.getByLabelText(/^Size/)).toHaveValue('')
    expect(screen.getByTestId('previous-size')).toHaveTextContent('Was "32".')
    await userEvent.selectOptions(screen.getByLabelText(/^Size/), 'M')
    expect(screen.queryByTestId('previous-size')).not.toBeInTheDocument()
  })

  test('changing the category clears the size', async () => {
    render(<EditItemForm itemId="item_1" initialItem={item()} />)
    await userEvent.selectOptions(screen.getByLabelText(/^Category/), 'Shoes')
    expect(screen.getByLabelText(/^Size/)).toHaveValue('')
    expect(optionValues(screen.getByLabelText(/^Size/))).toContain('EU 40')
  })
})
