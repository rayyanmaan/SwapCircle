import React from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import FilterSidebar from './FilterSidebar'

const base = {
  categories: [],
  locations: [],
  conditions: [],
  sizes: [],
  minCredits: null,
  maxCredits: null,
  availability: 'available',
}

function renderSidebar(filters = {}) {
  const onChange = jest.fn()
  render(<FilterSidebar filters={{ ...base, ...filters }} onChange={onChange} onClose={() => {}} />)
  return { onChange, sizeSection: within(screen.getByTestId('size-filter')) }
}

describe('FilterSidebar size filter', () => {
  test('with no category, shows every size grouped by type', () => {
    const { sizeSection } = renderSidebar()
    expect(sizeSection.getByText('Size')).toBeInTheDocument()
    expect(sizeSection.getByText('Clothing')).toBeInTheDocument()
    expect(sizeSection.getByText('Shoes')).toBeInTheDocument()
    expect(sizeSection.getByText('Accessories')).toBeInTheDocument()
    expect(sizeSection.getByLabelText('M')).toBeInTheDocument()
    expect(sizeSection.getByLabelText('EU 42')).toBeInTheDocument()
    expect(sizeSection.getByLabelText('One size')).toBeInTheDocument()
  })

  test('with a category, shows only its sizes', () => {
    const { sizeSection } = renderSidebar({ categories: ['Shoes'] })
    expect(sizeSection.getByLabelText('EU 35')).toBeInTheDocument()
    expect(sizeSection.queryByLabelText('M')).not.toBeInTheDocument()
    expect(sizeSection.queryByLabelText('One size')).not.toBeInTheDocument()
    expect(sizeSection.queryByText('Shoes')).not.toBeInTheDocument()
  })

  test('ticking sizes adds them to the filters', async () => {
    const { onChange, sizeSection } = renderSidebar()
    await userEvent.click(sizeSection.getByLabelText('M'))
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ sizes: ['M'] }))
    await userEvent.click(sizeSection.getByLabelText('EU 42'))
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ sizes: ['M', 'EU 42'] }))
  })

  test('picking a category drops sizes that no longer fit', async () => {
    const { onChange } = renderSidebar({ sizes: ['M', 'EU 42'] })
    await userEvent.click(screen.getByLabelText('Shoes'))
    expect(onChange).toHaveBeenLastCalledWith(
      expect.objectContaining({ categories: ['Shoes'], sizes: ['EU 42'] })
    )
  })

  test('clear all clears sizes', async () => {
    const { onChange } = renderSidebar({ sizes: ['M'] })
    await userEvent.click(screen.getByText('Clear all filters'))
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ sizes: [] }))
  })
})
