const ws = new WebSocket('ws://localhost:8765');
const messages = document.getElementById('messages');
const input = document.getElementById('input');

ws.onmessage = (e) => {
  const div = document.createElement('div');
  div.textContent = e.data;
  messages.appendChild(div);
};

function send() {
  if (input.value) {
    ws.send(input.value);
    input.value = '';
  }
}

input.addEventListener('keypress', (e) => {
  if (e.key === 'Enter') send();
});