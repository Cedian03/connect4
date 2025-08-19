const ws = new WebSocket('ws://localhost:8765');

let disk = null;
let disk_to_play = "X";

const emptyBoard = [
  [null, null, null, null, null, null],
  [null, null, null, null, null, null],
  [null, null, null, null, null, null],
  [null, null, null, null, null, null],
  [null, null, null, null, null, null],
  [null, null, null, null, null, null],
  [null, null, null, null, null, null],
]

ws.onmessage = (e) => {
  console.log(e.data);
  let msg = JSON.parse(e.data);

  switch (msg.type) {
    case "game":
      disk = msg.disk;
      break;
    case "state":
      updateBoard(msg.board);
      disk_to_play = msg.disk;
      break;
    case "finalState":
      alert(`${msg.winner} won`);
      updateBoard(emptyBoard);
      disk = null;
      disk_to_play = "X"
      break;
  }
};

function try_move(col) {
  if (disk_to_play == disk) {
    ws.send(JSON.stringify({
      "type": "move",
      "col": col
    }))
  }
}

function joinQueue() {
  ws.send(JSON.stringify({
    "type": "joinQueue"
  }))
}

function leaveQueue() {
  ws.send(JSON.stringify({
    "type": "leaveQueue"
  }))
}

function forfeit() {
  ws.send(JSON.stringify({
    "type": "forfeit"
  }))
}

function updateBoard(board) {
  const columns = document.querySelectorAll('.column');
    
  for (let col = 0; col < 7; col++) {
    const columnElement = columns[col];
    const cells = columnElement.querySelectorAll('a');
        
    for (let row = 0; row < 6; row++) {
      const cellValue = board[col][row];
      
      if (cellValue === null) {
        cells[row].textContent = '.';
      } else {
        cells[row].textContent = cellValue;
      }
    }
  }
}
