import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ReviewModal from './ReviewModal'

jest.mock('@/services/api')

function renderModal(props = {}) {
  const onClose = jest.fn()
  const onReviewed = jest.fn()
  render(
    <ReviewModal
      isOpen
      swapRequestId="req_1"
      otherName="Bob Patel"
      onClose={onClose}
      onReviewed={onReviewed}
      {...props}
    />
  )
  return { onClose, onReviewed }
}

describe('ReviewModal', () => {
  afterEach(() => jest.clearAllMocks())

  test('shows the prompt copy', () => {
    renderModal()
    expect(screen.getByRole('dialog', { name: 'How was your swap with Bob Patel?' })).toBeInTheDocument()
    expect(screen.getByPlaceholderText('Anything others should know? (optional)')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Post review' })).toBeInTheDocument()
  })

  test('renders nothing when closed', () => {
    renderModal({ isOpen: false })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  test('Post review waits for a star', async () => {
    renderModal()
    expect(screen.getByRole('button', { name: 'Post review' })).toBeDisabled()
    await userEvent.click(screen.getByRole('radio', { name: '4 stars' }))
    expect(screen.getByRole('radio', { name: '4 stars' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('button', { name: 'Post review' })).toBeEnabled()
  })

  test('posts the stars and comment for the swap', async () => {
    const { ratingAPI } = require('@/services/api')
    const { onReviewed } = renderModal()

    await userEvent.click(screen.getByRole('radio', { name: '5 stars' }))
    await userEvent.type(screen.getByRole('textbox'), 'Easy pickup')
    await userEvent.click(screen.getByRole('button', { name: 'Post review' }))

    expect(ratingAPI.createReview).toHaveBeenCalledWith({
      swapRequestId: 'req_1',
      stars: 5,
      text: 'Easy pickup',
    })
    await waitFor(() => expect(onReviewed).toHaveBeenCalledWith(expect.objectContaining({ stars: 5 })))
  })

  test('the comment stops at 300 characters and shows a count', async () => {
    renderModal()
    const box = screen.getByRole('textbox')
    expect(box).toHaveAttribute('maxLength', '300')
    await userEvent.type(box, 'abc')
    expect(screen.getByText('3/300')).toBeInTheDocument()
  })

  test('an already reviewed swap tells the caller to stop offering it', async () => {
    const { ratingAPI } = require('@/services/api')
    ratingAPI.createReview.mockRejectedValueOnce(Object.assign(new Error('Already'), { status: 409 }))
    const { onReviewed } = renderModal()

    await userEvent.click(screen.getByRole('radio', { name: '3 stars' }))
    await userEvent.click(screen.getByRole('button', { name: 'Post review' }))

    await waitFor(() => expect(onReviewed).toHaveBeenCalledWith({ alreadyReviewed: true }))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  test('any other failure shows the error and keeps the prompt open', async () => {
    const { ratingAPI } = require('@/services/api')
    ratingAPI.createReview.mockRejectedValueOnce(new Error('Something went wrong'))
    const { onReviewed } = renderModal()

    await userEvent.click(screen.getByRole('radio', { name: '2 stars' }))
    await userEvent.click(screen.getByRole('button', { name: 'Post review' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
    expect(onReviewed).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Post review' })).toBeEnabled()
  })

  test('Not now closes without posting', async () => {
    const { ratingAPI } = require('@/services/api')
    const { onClose } = renderModal()
    await userEvent.click(screen.getByRole('button', { name: 'Not now' }))
    expect(onClose).toHaveBeenCalled()
    expect(ratingAPI.createReview).not.toHaveBeenCalled()
  })
})
