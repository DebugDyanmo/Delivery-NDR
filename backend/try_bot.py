from app.agent.machine import start, step, write_result

def new():
    return start({"reason_code": "CUSTOMER_NOT_REACHABLE"})[0]

c = new()
print("Type a message. 'new' restarts, empty line quits.")
while text := input("you: "):
    if text == "new":
        c = new()
        continue
    replies, action = step(c, text)
    if action:
        replies += write_result(c, True)
    print("bot:", replies, "| state:", c.state, "| action:", action)
