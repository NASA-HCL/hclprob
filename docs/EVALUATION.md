# Prototype evaluation

Model mode: lexical + semantic.
Data: 68 solved tickets and 22 separate, hand-labelled starter test reports. Threshold: 55/100. The test labels have not been independently validated.

| Measure | Observed |
|---|---|
| Service classification | 21/22 |
| Priority matches expected label | 21/22 |
| Expected case in top 3 | 13/17 supported queries |
| Withheld fixes for unsupported issues | 5/5 |
| Median analysis time on this run | 149.7 ms |

## Worked examples and observed outputs

| Input | Predicted service / priority | Retrieved evidence (score and resolution) | Expected source |
|---|---|---|---|
| VPN sign-in loop. Since I changed my password remote access keeps asking me to sign in. Just me and I can still work via browser. | VPN / Low | IT-0001 (84) The analyst refreshed the saved VPN credentials and verified a successful reconnect. | IT-0001 |
| VPN unavailable. Our entire branch cannot start the shift. All users lost their tunnel. | VPN / High | IT-0002 (86) The network team restored the branch gateway and verified connectivity with two affected users. | IT-0002 |
| Remote access rejected. My client reports an expired certificate when connecting from home. | VPN / Urgency unknown | IT-0003 (89) The analyst renewed the approved client certificate and verified the connection. | IT-0003 |
| Outlook sending failure. The mailbox is full and Outlook rejects new messages. | Email / Urgency unknown | IT-0004 (85) The analyst helped the user archive mail under the retention policy and confirmed a test message was sent. | IT-0004 |
| Outlook sync issue. The toolbar says Working Offline even with an internet connection. | Email / Urgency unknown | IT-0005 (85) The analyst turned off Work Offline and confirmed that Outlook synchronized. | IT-0005 |
| Office printer stopped. Paper is jammed at the rear of the office printer. | Printing / Urgency unknown | IT-0008 (87) The technician cleared the paper path using the device instructions and printed a test page. | IT-0008 |
| Printer unreachable. This printer stopped responding after getting a new IP address. | Printing / Urgency unknown | IT-0009 (81) The analyst corrected the configured printer address and verified a test page. | IT-0009 |
| Account locked. I made too many failed attempts. Only me affected and I cannot work. | Access / Medium | IT-0010 (89) The service desk verified the employee identity and used its approved unlock procedure.<br>INC-1021 (78) Verified user identity via manager callback and employee ID check, unlocked account in Okta Admin Console, reset Okta Verify MFA factor, and guided user through QR re-enrollment on new device. | IT-0010 |
| MFA sign-in. I replaced my phone and no longer receive approval requests. | Access / Urgency unknown | IT-0011 (83) The analyst verified identity and completed approved MFA re-enrolment on the replacement device. | IT-0011 |
| Wi-Fi interruption. The whole office has lost wireless and there is no workaround. | Wi-Fi / High | IT-0013 (84) The network team restored the access point and verified connections from multiple devices. | IT-0013 |
| Cloud drive uploads. Upload stopped because the drive is full. | Files / Urgency unknown | IT-0015 (89) The analyst helped the owner archive approved files and verified that uploads resumed. | IT-0015 |
| Cloud drive not updating. The client says sync is paused on this machine. | Files / Urgency unknown | IT-0016 (91) The analyst resumed synchronization and checked that a new test file appeared online. | IT-0016 |
| VPN question. Something about remote access looks strange today. | VPN / Urgency unknown | No reliable past fix | None |
| Something broke. It stopped working. Please help. | Unknown / Urgency unknown | No reliable past fix | None |
| Printer display. The printer menu is now in another language. | Printing / Urgency unknown | No reliable past fix | None |
| VPN keeps dropping. The tunnel disconnects exactly every ten minutes during a call. | VPN / Urgency unknown | No reliable past fix | None |
| Outlook calendar. My calendar displays meetings in the wrong time zone. | Email / Urgency unknown | No reliable past fix | None |
| Wireless login. Company wireless says the certificate expired when connecting. | Wi-Fi / Urgency unknown | IT-0014 (87) The analyst renewed the approved wireless certificate and verified reconnection. | IT-0014 |
| Email bounce. Senders receive a mailbox capacity exceeded notice when writing to me. | Email / Urgency unknown | No reliable past fix | IT-0004 |
| Printer will not start. My documents are all waiting behind yesterday's print job. | Printing / Urgency unknown | No reliable past fix | IT-0007 |
| Second factor challenge. My replacement handset has no sign-in approval notifications. | Unknown / Urgency unknown | No reliable past fix | IT-0011 |
| VPN branch incident. All twenty colleagues at our depot have stopped working because the tunnel is down. | VPN / Urgency unknown | No reliable past fix | IT-0002 |

## Five unresolved incident reports

Only the title, description and symptoms are provided to the matcher. These reports are kept outside the library; the results below are candidate fixes without confirmed outcomes.

| Input ID | Issue | Ranked sources (scores) |
|---|---|---|
| INC-1056 | Outlook keeps asking for my password and flashes white MFA box | INC-1001 (86), INC-1004 (85), INC-1003 (81) |
| INC-1057 | AnyConnect VPN timing out with error 412 from home broadband | INC-1005 (91), INC-1007 (86) |
| INC-1058 | Checkout API throwing HTTP 500 too many clients on Postgres | INC-1013 (89), INC-1015 (82), INC-1014 (79) |
| INC-1059 | Custom legacy Fortran CAD solver throwing segmentation fault on Linux cluster | No reliable past fix |
| INC-1060 | System feels weird and slow today please check | No reliable past fix |

## Limits and timing study

Observed mismatches on these measures: Email bounce, Printer will not start, Second factor challenge, VPN branch incident.
Top-three coverage can hide irrelevant extra results. Similarity is not a calibrated probability. Ambiguous phrasing, mixed-service reports and missing impact need human review.
A human usefulness review and manual-versus-assisted resolution-time study are still needed. Runtime above measures search and classification only. See the README for the timed protocol.
