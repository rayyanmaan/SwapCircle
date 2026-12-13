import React from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import ProfileReviews, { reviewMonth } from './ProfileReviews'

jest.mock('@/services/api')

const reviews = [
  {
    id: 'r2',
    stars: 5,
    text: 'Easy pickup, jacket as described',
    item_title: 'Olive jacket',
    created_at: '2026-12-03T10:00:00',
    reviewer: { id: 'u2', username: 'bob', full_name: 'Bob Patel', profile_pic: null },
  },
  {
    id: 'r1',
    stars: 3,
    text: null,
    item_title: 'Denim skirt',
    created_at: '2026-11-20T10:00:00',
    reviewer: { id: 'u3', username: 'sam', full_name: null, profile_pic: null },
  },
]

async function renderReviews(data, props = {}) {
  const { ratingAPI } = require('@/services/api')
  ratingAPI.getUserReviews.mockResolvedValueOnce(data)
  render(<ProfileReviews userId="u1" averageRating={4} totalRatings={data.length} {...props} />)
  await waitFor(() => expect(screen.queryByText('Loading reviews...')).not.toBeInTheDocument())
  return ratingAPI
}

describe('ProfileReviews', () => {
  afterEach(() => jest.clearAllMocks())

  test('asks for the 10 most recent reviews of this person', async () => {
    const ratingAPI = await renderReviews(reviews)
    expect(ratingAPI.getUserReviews).toHaveBeenCalledWith('u1', 10)
  })

  test('shows the section, the average and the count', async () => {
    await renderReviews(reviews)
    expect(screen.getByRole('heading', { name: 'Reviews' })).toBeInTheDocument()
    const summary = screen.getByTestId('reviews-summary')
    expect(summary).toHaveTextContent('4.0')
    expect(summary).toHaveTextContent('2 reviews')
  })

  test('says 1 review for one', async () => {
    await renderReviews(reviews.slice(0, 1), { averageRating: 5, totalRatings: 1 })
    expect(screen.getByTestId('reviews-summary')).toHaveTextContent('1 review')
  })

  test('lists each review in the order given (newest first) with its details', async () => {
    await renderReviews(reviews)
    const items = screen.getAllByRole('listitem')
    expect(items).toHaveLength(2)

    const first = within(items[0])
    expect(first.getByRole('link', { name: 'Bob Patel' })).toHaveAttribute('href', '/profile/bob')
    expect(first.getByRole('img', { name: '5 out of 5 stars' })).toBeInTheDocument()
    expect(first.getByText('Easy pickup, jacket as described')).toBeInTheDocument()
    expect(first.getByText('Olive jacket')).toBeInTheDocument()
    expect(first.getByText('Dec 2026')).toBeInTheDocument()

    const second = within(items[1])
    expect(second.getByText('sam')).toBeInTheDocument()
    expect(second.getByText('Nov 2026')).toBeInTheDocument()
  })

  test('shows No reviews yet with no reviews, and no average', async () => {
    await renderReviews([], { averageRating: 0, totalRatings: 0 })
    expect(screen.getByText('No reviews yet.')).toBeInTheDocument()
    expect(screen.queryByTestId('reviews-summary')).not.toBeInTheDocument()
  })

  test('a comment is shown as plain text, never as markup', async () => {
    const text = '<b>bold</b><img src=x onerror="alert(1)">'
    await renderReviews([{ ...reviews[0], text }])
    expect(screen.getByText(text)).toBeInTheDocument()
    expect(document.querySelector('b')).toBeNull()
    expect(document.querySelector('img[src="x"]')).toBeNull()
  })

  test('a failed load shows No reviews yet', async () => {
    const { ratingAPI } = require('@/services/api')
    jest.spyOn(console, 'error').mockImplementation(() => {})
    ratingAPI.getUserReviews.mockRejectedValueOnce(new Error('down'))
    render(<ProfileReviews userId="u1" averageRating={0} totalRatings={0} />)
    expect(await screen.findByText('No reviews yet.')).toBeInTheDocument()
    console.error.mockRestore()
  })

  test('the month reads the stored time as UTC', () => {
    expect(reviewMonth('2026-12-01T00:30:00')).toBe('Dec 2026')
    expect(reviewMonth('2026-11-30T23:30:00Z')).toBe('Nov 2026')
    expect(reviewMonth(null)).toBe('')
  })
})
