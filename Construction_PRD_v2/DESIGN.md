# Visual specification — six authoritative screens
Use references/Site app mockups.pdf, pages 1–6. Preserve hierarchy, spacing, wording, control shape and role navigation. Approximate visual tokens (not original CSS): warm off-white #F3F1EC, white cards #FFFFFF, burnt safety orange #B34B00, charcoal #1C2023, muted grey #666A6D, borders #DAD8D1, green pale #E2F2E8, amber pale #FFF0C9, blue pale #E4ECF8, red pale #FBE5E3, peach #FBEBD9. Sample actual pixels and adjust during P0; typography is clean sans-serif with Nepali glyph support, original font unknown. Rounded cards ~14–20 logical px, large action tiles, pill chips, outline icons, bottom navigation, generous touch targets, fixed bottom primary action where shown. No new gradients, decorative illustrations or redesign. Responsive web derives same tokens; no supplied web layout. Use mockup fixtures only in tests/demo.

## M p1 — Store home
Header Store · Wed 16 Dec, Road Package 2, Site A, Synced green pill. Orange Receive material / सामग्री प्राप्त and charcoal Issue material / सामग्री निकासी; Stock, Transfer, Count tiles. Today 3 received, 5 issued. Needs attention: Cement OPC 53 42 bags / about 3 days (Low); Bitumen VG-30 12 t PO-0151 due today; Rebar 12 mm received 4.2 t vs ordered 4.0 t (Check); R-088 approved aggregate 20 mm 40 t from crusher (Ready). Bottom Home/Stock/Requests/More.

## M p2 — Receive material
Back, Offline · will sync amber pill. PO dropdown PO-0142 Cement OPC 53; +/- 200 bags; ordered 400 from Himalaya Supplies, remaining 200. Vehicle Lu 3 Kha 4821, challan CH-77310; Good/Damaged/Short chips, photo dashed action, optional note, orange Confirm receipt and Save as draft. Verify quantity preview and durable draft.

## M p3 — Issue material
Synced; frequent chips Cement OPC 53, Rebar 16 mm, Bitumen VG-30, Diesel. Selected Rebar 16 mm Fe500, 3240 kg Store A. Work dropdown Bridge B-7 · Pier P2 footing, automatic BR-P2-STL. +/- 600 kg; green Within plan card allowance 5200, issued 3100 -> 3700, stock left 2640 kg. Recipient Foreman, Pier P2 gang; Confirm issue/Cancel.

## M p4 — Engineer home
Site engineer · Wed 16 Dec, Bridge B-7 Site B, Synced. Orange Daily report / दैनिक प्रतिवेदन and charcoal Request material / सामग्री माग. Progress due 6 pm: concrete 18/24 m³, rebar 2.1/2.5 t, shuttering 60/60 m²; orange incomplete bars, green complete. Materials cement 1.5 days, steel 4, aggregate 9; machines EX-03 6.5 h worked, TM-02 Idle 2 h. Home/Report/Requests/More.

## M p5 — Daily report
Date and four steps Work/Labour/Machines/Photos; Clear/Cloudy/Rain chips; planned and done cards for concrete M25 24/18 m³, rebar Fe500 2.5/2.1 t, shuttering 60/60 m². Peach suggestion cement 135 bags, steel 2100 kg; Create issue request; Save draft and Next: Labour. Other three steps referenced but layouts absent; use same components, owner review before implementation. Recipe values must be configured, not inferred from sample.

## M p6 — Request material
Synced, work item dropdown, needed by Fri 18 Dec, Normal/Urgent chips. Two item cards: Cement OPC 53 300 bags, 120 on site/about 1.5 days, Needs PO; Aggregate 20 mm 12 m³, own crusher stock, From crusher. Add another item dashed action, optional approver note, peach routing explanation (approver sees item/quantity/budget left; cement purchasing; aggregate internal transfer). Send for approval and Save draft. Mixed line routing test mandatory.

## Additional screens
Only screens necessary to implement PRD modules, using same component system. Purchasing/approval and rental/equipment sets mentioned C22–23 but not supplied; do not claim pixel matching. Stock, transfer, count, requests, More and report steps have no detailed mockups. Produce minimal wireframes using the shared theme and implement them without a signoff gate. Visual regression for six supplied screens at matching aspect ratio, test small screens and Nepali labels, no clipping. Keep actual data dynamic.
