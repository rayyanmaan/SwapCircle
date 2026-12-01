// In-memory access token storage with cross-tab sync via BroadcastChannel
let _token = null;

const _channel =
  typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('sc-auth') : null;

if (_channel) {
  _channel.onmessage = (event) => {
    _token = event.data;
  };
}

export const getAccessToken = () => _token;

export const setAccessToken = (token) => {
  _token = token;
  if (_channel) {
    _channel.postMessage(token);
  }
};

export const clearAccessToken = () => {
  _token = null;
  if (_channel) {
    _channel.postMessage(null);
  }
};
