// Manual Jest mock for api.js - keeps tests deterministic by stubbing network behavior.
const mockUser = { id: 'user_1', username: 'tester', credits: 10, full_name: 'Test User' }

const authAPI = {
  login: jest.fn(async (email, password) => {
    // Simple successful login stub
    if (email === 'bad@example.com') throw new Error('Invalid credentials')
    // Simulate storage of token/user
    if (typeof window !== 'undefined') {
      localStorage.setItem('token', 'fake-token')
      localStorage.setItem('user', JSON.stringify(mockUser))
    }
    return { user: mockUser, token: 'fake-token' }
  }),
  register: jest.fn(async (email, password, username, fullName) => {
    return { token: 'fake-token', user: { id: 'new_user', username, full_name: fullName } }
  }),
  getCurrentUser: jest.fn(async () => mockUser),
  // AuthContext initializes via cookie refresh; mirror the localStorage token
  // so tests that set/clear the token drive authenticated/unauthenticated state.
  refreshSession: jest.fn(async () => {
    if (typeof window !== 'undefined' && localStorage.getItem('token')) return true
    return false
  }),
  logout: jest.fn(() => {
    if (typeof window !== 'undefined') {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
    }
  }),
}

// Other API modules used by components can be stubbed as needed.
const itemAPI = {
  getFeatured: jest.fn(async () => []),
}

const itemsAPI = {
  getItems: jest.fn(async () => []),
  getSwapRequests: jest.fn(async () => ({ as_owner: [], as_requester: [] })),
  getSwapHistory: jest.fn(async () => []),
  approveSwapRequest: jest.fn(async () => ({ status: 'approved' })),
  rejectSwapRequest: jest.fn(async () => ({ status: 'rejected' })),
  cancelSwapRequest: jest.fn(async () => ({ status: 'cancelled' })),
  confirmSwap: jest.fn(async () => ({ status: 'completed', message: 'Swap complete.' })),
  openSwapConversation: jest.fn(async () => ({ id: 'conv_1' })),
  declineAtPickup: jest.fn(async () => ({
    status: 'declined_at_pickup',
    message: 'Your 3 credits are back.',
  })),
}

const conversationsAPI = {
  list: jest.fn(async () => []),
  open: jest.fn(async (itemId) => ({ id: 'conv_1', item_id: itemId, role: 'buyer' })),
  getUnreadCount: jest.fn(async () => ({ count: 0 })),
  get: jest.fn(async () => null),
  getMessages: jest.fn(async () => []),
  send: jest.fn(async (conversationId, body) => ({
    id: `msg_${Date.now()}`,
    conversation_id: conversationId,
    sender_id: 'user_1',
    type: 'text',
    body,
    created_at: new Date().toISOString(),
  })),
  markRead: jest.fn(async () => ({ status: 'ok', unread_count: 0 })),
  getPickupSpots: jest.fn(async () => ({
    spots: ['Library entrance', 'Main building lobby', 'Student center', 'Residence hall lobby'],
  })),
  suggestPickup: jest.fn(async (conversationId, { time, spot, note }) => ({
    id: `msg_${Date.now()}`,
    conversation_id: conversationId,
    sender_id: 'user_1',
    type: 'pickup_proposal',
    body: `Pickup: ${spot}`,
    pickup: { time, spot, note: note || null, status: 'suggested', proposed_by: 'user_1' },
    created_at: new Date().toISOString(),
  })),
  acceptPickup: jest.fn(async () => ({ message: null, swap: null })),
}

const ratingAPI = {
  createReview: jest.fn(async ({ swapRequestId, stars, text }) => ({
    id: 'review_1',
    swap_request_id: swapRequestId,
    rater_user_id: 'user_1',
    rated_user_id: 'user_2',
    stars,
    text: text || null,
    created_at: new Date().toISOString(),
  })),
  getUserReviews: jest.fn(async () => []),
  getMyReview: jest.fn(async () => ({ reviewed: false, review: null })),
  getRatingStats: jest.fn(async () => ({ average_rating: 0, total_ratings: 0 })),
}

const userAPI = {
  getUserSwapHistory: jest.fn(async () => []),
}

module.exports = {
  authAPI,
  userAPI,
  itemAPI,
  itemsAPI,
  conversationsAPI,
  ratingAPI,
}
