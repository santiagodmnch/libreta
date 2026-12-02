2. DESIGN.md: How and Why You Built It
Whereas your README.md is a user’s manual, your DESIGN.md is a technical tour of your project under its hood. Write it for a fellow programmer who has taken CS50: someone who doesn’t need basic concepts explained but who has never seen your code.

Be specific. Refer to your actual files, functions, routes, and tables by name (e.g., “score() in helpers.py”). Generic statements like “I used Flask because it is a popular framework” tell us little; statements like “I store each user’s history in a separate history table, rather than in a column of users, so that…” tell us a lot.

Your DESIGN.md must include a section for each of the below.

Overview. How your project is structured. What are its main files or components, what is each responsible for, and how do they fit together? (A diagram is welcome but not required.)
Key design decisions. At least three significant decisions you made. For each, explain what you chose, what alternatives you considered, why you chose as you did, and what tradeoffs you accepted. Decisions might involve your choice of language or framework, how you structured your data or database, how you organized your code, how you handled a tricky feature, or what you chose to leave out.
A challenge you overcame. Describe at least one bug or problem that took real effort to solve: what the symptom was, how you figured out its cause, and how you fixed it.
Looking back. What would you do differently if you started over, and what would you add with more time?
AI disclosure. How you used AI tools, if at all. Specifically:
Which tools you used, and for what (e.g., brainstorming, learning a new library, debugging, generating boilerplate, writing features, writing documentation).
Two or three representative examples of your use of AI. For each, briefly summarize what you asked, what you got back, and what you did with it: did you use it as-is, modify it, or reject it, and why?
Which parts of your project, if any, are substantially AI-generated.
If you didn’t use AI at all, you should indicate so as well.
In your code itself, please cite any substantial AI-generated code with a comment, just as you would cite code from any other source. For example:

# The following function was generated with the help of ChatGPT and then modified to…

I used AI to improve the site's UI. For example, the home.html page includes Tailwind classes that ChatGPT drafted and I modified to achieve it's final look. AI was also used for debugging