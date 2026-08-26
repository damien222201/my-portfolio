(function () {
  const socket = io();

  const state = {
    currentChannel: null, // { type: 'dm'|'group', id: string (username or group id), name, groupId, inviteToken }
    groups: [],
    openDMs: [],
  };

  const el = {
    searchInput: document.getElementById('user-search'),
    searchBtn: document.getElementById('user-search-btn'),
    searchResults: document.getElementById('search-results'),
    channelList: document.getElementById('channel-list'),
    channelTitle: document.getElementById('channel-title'),
    channelMeta: document.getElementById('channel-meta'),
    messagesView: document.getElementById('messages-view'),
    msgInput: document.getElementById('msg-input'),
    sendBtn: document.getElementById('send-btn'),
    inviteBtn: document.getElementById('invite-btn'),
    newGroupBtn: document.getElementById('new-group-btn'),
    logoutBtn: document.getElementById('logout-btn'),
    newGroupModal: document.getElementById('new-group-modal'),
    groupNameInput: document.getElementById('group-name-input'),
    groupCreateBtn: document.getElementById('group-create-btn'),
    groupCancelBtn: document.getElementById('group-cancel-btn'),
    inviteModal: document.getElementById('invite-modal'),
    inviteLinkText: document.getElementById('invite-link-text'),
    inviteCopyBtn: document.getElementById('invite-copy-btn'),
    inviteCloseBtn: document.getElementById('invite-close-btn'),
  };

  function fmtTime(iso) {
    try {
      const d = new Date(iso + 'Z');
      return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch (e) {
      return '';
    }
  }

  function renderMessage(sender, body, ts, isSelf) {
    const row = document.createElement('div');
    row.className = 'msg-row' + (isSelf ? ' self' : '');
    row.innerHTML =
      '<span class="ts">' + fmtTime(ts) + '</span>' +
      '<span class="who">' + escapeHtml(sender) + '</span>' +
      '<span class="body">' + escapeHtml(body) + '</span>';
    el.messagesView.appendChild(row);
    el.messagesView.scrollTop = el.messagesView.scrollHeight;
  }

  function escapeHtml(str) {
    const d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
  }

  function clearMessages() {
    el.messagesView.innerHTML = '';
  }

  function setEmptyState() {
    el.messagesView.innerHTML =
      '<div class="empty-state"><div class="big">&gt;_</div><div>no channel open</div>' +
      '<div style="margin-top:6px; font-size:0.75rem;">search a username on the left, or create/join a group</div></div>';
  }

  function activateChannelUI(channel) {
    document.querySelectorAll('.channel-item').forEach(item => item.classList.remove('active'));
    const target = document.querySelector('[data-channel-key="' + channel.key + '"]');
    if (target) target.classList.add('active');

    el.msgInput.disabled = false;
    el.sendBtn.disabled = false;
    el.msgInput.focus();

    if (channel.type === 'dm') {
      el.channelTitle.innerHTML = '<span class="prefix">@</span>' + escapeHtml(channel.name);
      el.channelMeta.textContent = 'direct message';
      el.inviteBtn.classList.add('hidden');
    } else {
      el.channelTitle.innerHTML = '<span class="prefix">#</span>' + escapeHtml(channel.name);
      el.channelMeta.textContent = 'group channel';
      el.inviteBtn.classList.remove('hidden');
    }
  }

  async function openDM(username) {
    state.currentChannel = { type: 'dm', name: username, key: 'dm-' + username };
    ensureChannelListed(state.currentChannel);
    activateChannelUI(state.currentChannel);
    clearMessages();

    socket.emit('join_dm', { username });

    try {
      const res = await fetch('/api/dm/' + encodeURIComponent(username) + '/history');
      if (res.ok) {
        const history = await res.json();
        history.forEach(m => renderMessage(m.sender, m.body, m.created_at, m.sender === window.CURRENT_USER));
      }
    } catch (e) { /* ignore */ }
  }

  async function openGroup(group) {
    state.currentChannel = {
      type: 'group', name: group.name, key: 'group-' + group.id,
      groupId: group.id, inviteToken: group.invite_token,
    };
    ensureChannelListed(state.currentChannel);
    activateChannelUI(state.currentChannel);
    clearMessages();

    socket.emit('join_group', { group_id: group.id });

    try {
      const res = await fetch('/api/groups/' + group.id + '/history');
      if (res.ok) {
        const history = await res.json();
        history.forEach(m => renderMessage(m.sender, m.body, m.created_at, m.sender === window.CURRENT_USER));
      }
    } catch (e) { /* ignore */ }
  }

  function ensureChannelListed(channel) {
    if (document.querySelector('[data-channel-key="' + channel.key + '"]')) return;

    const placeholder = el.channelList.querySelector('div[style]');
    if (placeholder) placeholder.remove();

    const item = document.createElement('div');
    item.className = 'channel-item';
    item.dataset.channelKey = channel.key;
    item.innerHTML = '<span class="prefix">' + (channel.type === 'dm' ? '@' : '#') + '</span>' + escapeHtml(channel.name);
    item.addEventListener('click', () => {
      if (channel.type === 'dm') openDM(channel.name);
      else openGroup({ id: channel.groupId, name: channel.name, invite_token: channel.inviteToken });
    });
    el.channelList.appendChild(item);
  }

  // --- User search ---
  let searchTimeout;
  el.searchInput.addEventListener('input', () => {
    clearTimeout(searchTimeout);
    const q = el.searchInput.value.trim();
    if (!q) { el.searchResults.innerHTML = ''; return; }
    searchTimeout = setTimeout(() => doSearch(q), 250);
  });
  el.searchBtn.addEventListener('click', () => doSearch(el.searchInput.value.trim()));

  async function doSearch(q) {
    if (!q) return;
    try {
      const res = await fetch('/api/users/search?q=' + encodeURIComponent(q));
      const results = await res.json();
      el.searchResults.innerHTML = '';
      results.forEach(u => {
        const item = document.createElement('div');
        item.className = 'search-result-item';
        item.textContent = '@' + u.username;
        item.addEventListener('click', () => {
          openDM(u.username);
          el.searchResults.innerHTML = '';
          el.searchInput.value = '';
        });
        el.searchResults.appendChild(item);
      });
      if (results.length === 0) {
        el.searchResults.innerHTML = '<div class="search-result-item" style="color:var(--fg-dim); cursor:default;">no users found</div>';
      }
    } catch (e) { /* ignore */ }
  }

  // --- Sending messages ---
  function sendCurrentMessage() {
    const body = el.msgInput.value.trim();
    if (!body || !state.currentChannel) return;
    if (state.currentChannel.type === 'dm') {
      socket.emit('dm_message', { username: state.currentChannel.name, body });
    } else {
      socket.emit('group_message', { group_id: state.currentChannel.groupId, body });
    }
    el.msgInput.value = '';
  }
  el.sendBtn.addEventListener('click', sendCurrentMessage);
  el.msgInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') sendCurrentMessage();
  });

  // --- Socket listeners ---
  socket.on('dm_message', (data) => {
    if (state.currentChannel && state.currentChannel.type === 'dm' &&
        (data.sender === state.currentChannel.name || data.sender === window.CURRENT_USER)) {
      renderMessage(data.sender, data.body, data.created_at, data.sender === window.CURRENT_USER);
    }
  });

  socket.on('group_message', (data) => {
    if (state.currentChannel && state.currentChannel.type === 'group' &&
        state.currentChannel.groupId === data.group_id) {
      renderMessage(data.sender, data.body, data.created_at, data.sender === window.CURRENT_USER);
    }
  });

  // --- Groups: load, create, join via invite ---
  async function loadGroups() {
    try {
      const res = await fetch('/api/groups');
      const groups = await res.json();
      state.groups = groups;
      groups.forEach(g => {
        ensureChannelListed({ type: 'group', name: g.name, key: 'group-' + g.id, groupId: g.id, inviteToken: g.invite_token });
        socket.emit('join_group', { group_id: g.id });
      });
    } catch (e) { /* ignore */ }
  }

  el.newGroupBtn.addEventListener('click', () => {
    el.groupNameInput.value = '';
    el.newGroupModal.classList.remove('hidden');
    el.groupNameInput.focus();
  });
  el.groupCancelBtn.addEventListener('click', () => el.newGroupModal.classList.add('hidden'));

  el.groupCreateBtn.addEventListener('click', async () => {
    const name = el.groupNameInput.value.trim();
    if (!name) return;
    try {
      const res = await fetch('/api/groups', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
      });
      const group = await res.json();
      if (res.ok) {
        el.newGroupModal.classList.add('hidden');
        openGroup(group);
      }
    } catch (e) { /* ignore */ }
  });

  el.inviteBtn.addEventListener('click', () => {
    if (!state.currentChannel || state.currentChannel.type !== 'group') return;
    const link = window.location.origin + '/join/' + state.currentChannel.inviteToken;
    el.inviteLinkText.textContent = link;
    el.inviteModal.classList.remove('hidden');
  });
  el.inviteCloseBtn.addEventListener('click', () => el.inviteModal.classList.add('hidden'));
  el.inviteCopyBtn.addEventListener('click', () => {
    navigator.clipboard.writeText(el.inviteLinkText.textContent).then(() => {
      el.inviteCopyBtn.textContent = 'copied!';
      setTimeout(() => el.inviteCopyBtn.textContent = 'copy', 1200);
    });
  });

  el.logoutBtn.addEventListener('click', async () => {
    await fetch('/api/logout', { method: 'POST' });
    window.location.href = '/';
  });

  // Init
  loadGroups();
})();
