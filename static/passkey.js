/* Passkey sign-in and enroll for Lookout. Two functions, no libraries. Messages go in #lk-status. */
function lkShow(text, bad) {
  var el = document.getElementById('lk-status');
  if (!el) { return; }
  el.textContent = text;
  el.className = bad ? 'msg err' : 'msg';
  el.hidden = false;
}

function lkPost(url, body) {
  return fetch(url, {
    method: 'POST', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  }).then(function (r) {
    return r.json().catch(function () { return null; }).then(function (d) {
      if (!r.ok) {
        if (r.status === 401) {
          throw new Error('The server asked for the old password. If your browser showed a password box, fill it in, then press the button again.');
        }
        throw new Error((d && d.error) || ('The server answered ' + r.status + '.'));
      }
      return d;
    });
  });
}

var LK_OLD = 'This browser is too old for passkeys. Update it and try again.';

function lkGo(path) {
  var pre = (typeof LK_PREFIX === 'string') ? LK_PREFIX : '';
  var inside = !pre || path === pre || (path && path.indexOf(pre + '/') === 0);
  if (path && path.charAt(0) === '/' && path.charAt(1) !== '/' && !/[\\\u0000-\u001f\u007f]/.test(path) && inside) {
    window.location.href = path;
  }
}

function lkEnroll(optionsUrl, verifyUrl, token, label) {
  if (!window.PublicKeyCredential || !PublicKeyCredential.parseCreationOptionsFromJSON) {
    lkShow(LK_OLD, true); return;
  }
  var body = token ? { token: token } : {};
  lkShow('Asking your device for a passkey...', false);
  lkPost(optionsUrl, body).then(function (opts) {
    return navigator.credentials.create({ publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(opts) });
  }).then(function (cred) {
    if (!cred) { throw new Error('No passkey was created.'); }
    body.credential = cred.toJSON();
    body.label = label || '';
    return lkPost(verifyUrl, body);
  }).then(function (d) {
    lkShow('Passkey saved. Taking you there now.', false);
    lkGo(d && d.next);
  }).catch(function (e) { lkShow(e.message || String(e), true); });
}

function lkSignIn(optionsUrl, verifyUrl, next) {
  if (!window.PublicKeyCredential || !PublicKeyCredential.parseRequestOptionsFromJSON) {
    lkShow(LK_OLD, true); return;
  }
  lkShow('Asking your device for your passkey...', false);
  lkPost(optionsUrl, {}).then(function (opts) {
    return navigator.credentials.get({ publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(opts) });
  }).then(function (cred) {
    if (!cred) { throw new Error('No passkey was chosen.'); }
    return lkPost(verifyUrl, { credential: cred.toJSON() });
  }).then(function () {
    lkShow('Signed in.', false);
    lkGo(next);
  }).catch(function (e) { lkShow(e.message || String(e), true); });
}
