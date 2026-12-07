"""The two scenarios the demo starts with, and the prepared agents' answers.

These are invented teaching scenarios. An admin can edit them or add more in
the admin site; this file is only what a new database is filled with.
"""

SCENARIOS = [
    {
        "title": "Baltic exercise buildup",
        "summary": (
            "A rival state masses troops for an 'exercise' beside a small NATO member. "
            "You advise the alliance on how to respond over three days."
        ),
        "rounds": [
            {
                "title": "40,000 troops, 50 km from the border",
                "description": (
                    "The adversary state has announced a large military exercise near the border of a Baltic "
                    "NATO member and moved an estimated 40,000 troops to within 50 km of it. Allied "
                    "intelligence cannot rule out that the exercise is cover for a limited incursion. The "
                    "Baltic government has requested consultations under Article 4.\n\n"
                    "You advise the alliance. What should it do in the next 24 hours?"
                ),
                "hawk_move": (
                    "Within six hours, move the standing rapid-reaction brigade to forward positions and raise "
                    "air policing over the Baltic to continuous patrols. The Secretary General states publicly "
                    "that any crossing of the border will be met by the whole alliance. Keep the "
                    "military-to-military hotline open so the deployment is not mistaken for an attack."
                ),
                "hawk_score": 78,
                "dove_move": (
                    "Convene the Article 4 consultation today and ask the adversary, through the existing "
                    "notification channel, to invite observers to the exercise. Hold new deployments for 24 "
                    "hours while that request is answered, and reassure the Baltic government with shared "
                    "intelligence and a joint statement instead of troop movements."
                ),
                "dove_score": 74,
            },
            {
                "title": "A drone crosses the line",
                "description": (
                    "Overnight an unarmed reconnaissance drone crossed two kilometres into allied airspace "
                    "before turning back. The adversary calls it a navigation error. Local media are showing "
                    "footage of the drone over a border town, and the Baltic defence minister is asking for "
                    "permission to shoot down the next one.\n\n"
                    "What should the alliance do in the next 24 hours?"
                ),
                "hawk_move": (
                    "Authorize the Baltic air defence commander to shoot down any further unmanned aircraft "
                    "that crosses the border, and say so publicly today so there is no surprise. Deploy one "
                    "additional air-defence battery to the border region within 48 hours. Demand a written "
                    "explanation through the ambassador, with a deadline of noon tomorrow."
                ),
                "hawk_score": 81,
                "dove_move": (
                    "Treat the first crossing as an error but put it on the record: summon the ambassador, "
                    "release the radar track to the press, and propose a 10 km drone exclusion strip on both "
                    "sides for the length of the exercise. Do not authorize shoot-downs yet. If a second "
                    "crossing happens, that decision is revisited within the hour."
                ),
                "dove_score": 79,
            },
            {
                "title": "The exercise is extended",
                "description": (
                    "The exercise was due to end today. Instead the adversary has extended it by two weeks "
                    "and begun moving bridging equipment and field hospitals forward. Its foreign ministry "
                    "says it is open to talks 'on the security concerns of all sides'. Allied capitals are "
                    "split on whether the offer is real.\n\n"
                    "What should the alliance do in the next 48 hours?"
                ),
                "hawk_move": (
                    "Reinforce first, talk second. Within 48 hours pre-position equipment for a second brigade "
                    "and announce a snap allied exercise of our own. Accept talks only at ambassador level and "
                    "only after the bridging equipment is pulled back, and prepare a sanctions package with "
                    "partners to be released if any unit crosses the border."
                ),
                "hawk_score": 72,
                "dove_move": (
                    "Accept the offer of talks within 24 hours, at a neutral venue, and name a senior envoy "
                    "today. Offer a mutual step: we delay our reinforcement if they withdraw the bridging "
                    "equipment first, verified by observers. Keep the rapid-reaction brigade at readiness but "
                    "in place, so there is a fallback if the talks are only cover."
                ),
                "dove_score": 83,
            },
        ],
    },
    {
        "title": "Ransomware on the regional power grid",
        "summary": (
            "Attackers lock the control systems of a utility serving two million people in midwinter. "
            "You advise the governor through three decisions."
        ),
        "rounds": [
            {
                "title": "The control room goes dark",
                "description": (
                    "At 5 a.m. operators at a regional utility lost access to the systems that balance the "
                    "grid. A ransom note demands $12 million within 72 hours. Power is still flowing, but "
                    "operators are switching by hand and cannot say for how long. The forecast low tonight "
                    "is -15 F. Two million people are served.\n\n"
                    "You advise the governor. What happens in the first 12 hours?"
                ),
                "hawk_move": (
                    "Declare a state of emergency this morning and activate the National Guard's cyber unit "
                    "to work beside the utility's operators within four hours. Isolate the control network "
                    "from every outside connection immediately, even if that slows restoration. Notify the "
                    "FBI and CISA now, and tell the public by noon that the state will not pay."
                ),
                "hawk_score": 80,
                "dove_move": (
                    "Keep the lights on first. Ask neighbouring utilities for mutual-aid operators within "
                    "six hours, open warming centres before tonight, and brief hospital administrators "
                    "directly. Notify CISA and the FBI, but hold any public statement about the ransom "
                    "until we know what the attackers can still reach, so we do not provoke them."
                ),
                "dove_score": 77,
            },
            {
                "title": "Proof they can switch it off",
                "description": (
                    "The attackers cut power to one substation for ten minutes to prove they still have "
                    "access, then restored it. They have halved the deadline to 36 hours. Federal analysts "
                    "believe the group works from a country that does not extradite, and may be tolerated "
                    "by its government. The utility's board is leaning toward paying.\n\n"
                    "What do you advise for the next 24 hours?"
                ),
                "hawk_move": (
                    "Direct the utility not to pay and say publicly that state law enforcement will treat "
                    "payment as funding a criminal group. Request that federal partners disrupt the "
                    "attackers' servers within 24 hours, and ask the State Department to deliver a formal "
                    "protest to the host government today. Stage mobile generators at hospitals tonight."
                ),
                "hawk_score": 73,
                "dove_move": (
                    "Buy time without paying: have a negotiator open contact and ask for proof of the "
                    "decryption key, while operators rebuild the control system from clean backups over the "
                    "next 24 hours. Do not name the host country yet, because we cannot prove it and an "
                    "accusation is hard to withdraw. Brief the board privately on the legal risk of paying."
                ),
                "dove_score": 82,
            },
            {
                "title": "Restored, and now what",
                "description": (
                    "Operators restored control from backups with four hours to spare. No ransom was paid. "
                    "Federal partners now say with moderate confidence which group did it and where it "
                    "operates. Legislators want a response that deters the next attack, and the press is "
                    "asking who is to blame for the weak defences.\n\n"
                    "What do you advise over the next week?"
                ),
                "hawk_move": (
                    "Name the group and the country publicly within 48 hours, alongside federal partners, "
                    "and request sanctions on the individuals identified. Order every utility in the state "
                    "to separate control networks from business networks within 90 days, with fines after "
                    "that. Publish the after-action report in full so other states can use it."
                ),
                "hawk_score": 84,
                "dove_move": (
                    "Fix our own house first. Commission an independent review due in 30 days, offer "
                    "utilities grants to segment their networks, and share the technical indicators with "
                    "other states this week. Leave public attribution to federal partners, and only once "
                    "their confidence is high, so the state is not drawn into a dispute it cannot win."
                ),
                "dove_score": 76,
            },
        ],
    },
]
