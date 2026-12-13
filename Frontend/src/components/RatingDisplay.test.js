import { render, screen } from '@testing-library/react'
import RatingDisplay from './RatingDisplay'

describe('RatingDisplay', () => {
  test('with no reviews it says so', () => {
    render(<RatingDisplay averageRating={0} totalRatings={0} />)
    expect(screen.getByText('No reviews yet')).toBeInTheDocument()
  })

  test('one review is counted in the singular', () => {
    render(<RatingDisplay averageRating={4} totalRatings={1} />)
    expect(screen.getByText('4.0')).toBeInTheDocument()
    expect(screen.getByText('(1 review)')).toBeInTheDocument()
  })

  test('several reviews are counted in the plural', () => {
    render(<RatingDisplay averageRating={4.5} totalRatings={3} />)
    expect(screen.getByText('(3 reviews)')).toBeInTheDocument()
  })
})
