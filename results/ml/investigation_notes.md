# Draft investigation notes - sample of the review queue

Two items per SQL rule, plus the three most unusual items that no rule flagged. Written automatically from each item's features (template, no AI service needed). Every note is a lead to check, not a finding. All data is synthetic.

### Invoice 100046 - Medina Machine Works LP
- **Amount:** $7,673.74, invoice A-55586 dated 2025-01-03, paid 2025-02-04 (payment P000093)
- **Scores:** anomaly rank 140 of 5781; supervised probability 0.12; SQL rules hit: Benford vendor
- **Why it stands out:** This vendor's amounts do not follow the usual first-digit pattern (Benford MAD 0.136).
- **Suggested next steps:** Trace the payment to the bank statement and confirm goods or services were received.

### Invoice 104505 - Medina Machine Works LP
- **Amount:** $7,798.59, invoice A-55853 dated 2025-09-12, paid 2025-10-14 (payment P004501)
- **Scores:** anomaly rank 235 of 5781; supervised probability 0.14; SQL rules hit: Benford vendor
- **Why it stands out:** This vendor's amounts do not follow the usual first-digit pattern (Benford MAD 0.136).
- **Suggested next steps:** Trace the payment to the bank statement and confirm goods or services were received.

### Invoice 103189 - Gulf Coast Fastener Co LLC
- **Amount:** $982.00, invoice INV36203 dated 2025-06-27, paid 2025-07-29 (payment P003174)
- **Scores:** anomaly rank 547 of 5781; supervised probability 0.00; SQL rules hit: Duplicate invoice
- **Why it stands out:** An invoice with the same amount and a near-identical number was already paid.
- **Suggested next steps:** Compare both invoices to the PO and receiving record and ask the vendor for a statement; trace the payment to the bank statement and confirm goods or services were received.

### Invoice 103896 - Big Thicket Freight Corp
- **Amount:** $4,489.25, invoice 34916A dated 2025-08-10, paid 2025-08-26 (payment P003657)
- **Scores:** anomaly rank 645 of 5781; supervised probability 0.00; SQL rules hit: Duplicate invoice
- **Why it stands out:** An invoice with the same amount and a near-identical number was already paid; the amount is 10.4x this vendor's usual invoice.
- **Suggested next steps:** Compare both invoices to the PO and receiving record and ask the vendor for a statement; trace the payment to the bank statement and confirm goods or services were received.

### Invoice 102309 - Gulf Coast Fastener Co LP
- **Amount:** $416.00, invoice A-48981 dated 2025-05-08, paid 2025-05-19 (payment P001887)
- **Scores:** anomaly rank 37 of 5781; supervised probability 1.00; SQL rules hit: Paid before setup
- **Why it stands out:** The payment went out 37 days before the vendor was set up.
- **Suggested next steps:** Pull the vendor setup form and who approved it; confirm the vendor exists (registration, phone, site); trace the payment to the bank statement and confirm goods or services were received.

### Invoice 101894 - Gulf Coast Fastener Co LP
- **Amount:** $5,153.00, invoice A-49011 dated 2025-04-16, paid 2025-04-28 (payment P001541)
- **Scores:** anomaly rank 25 of 5781; supervised probability 0.98; SQL rules hit: Paid before setup
- **Why it stands out:** The payment went out 58 days before the vendor was set up; the amount is 8.2x this vendor's usual invoice.
- **Suggested next steps:** Pull the vendor setup form and who approved it; confirm the vendor exists (registration, phone, site); trace the payment to the bank statement and confirm goods or services were received.

### Invoice 100860 - Brazos Welding Supply Inc
- **Amount:** $10,000.00, invoice TX-36198 dated 2025-02-19, paid 2025-03-06 (payment P000615)
- **Scores:** anomaly rank 1 of 5781; supervised probability 1.00; SQL rules hit: Round dollar
- **Why it stands out:** The amount is an exact multiple of $1,000; the amount is 27.1x this vendor's usual invoice.
- **Suggested next steps:** Trace the payment to the bank statement and confirm goods or services were received.

### Invoice 104468 - Cross Timbers Fastener Co LP
- **Amount:** $8,000.00, invoice A-13615 dated 2025-09-10, paid 2025-09-25 (payment P004212)
- **Scores:** anomaly rank 3 of 5781; supervised probability 1.00; SQL rules hit: Round dollar
- **Why it stands out:** The amount is an exact multiple of $1,000; the amount is 18.1x this vendor's usual invoice.
- **Suggested next steps:** Trace the payment to the bank statement and confirm goods or services were received.

### Invoice 104710 - Pecos Ridge Supply Co
- **Amount:** $2,350.31, invoice INV-59350 dated 2025-09-24, paid 2025-11-13 (payment P004957)
- **Scores:** anomaly rank 229 of 5781; supervised probability 1.00; SQL rules hit: Split under limit; Vendor = employee
- **Why it stands out:** The vendor's bank account or street address matches an employee record; it is 94% of the approver's limit, with 1 other invoice(s) from this vendor approved by the same person within a week.
- **Suggested next steps:** Pull the vendor setup form and who approved it; confirm the vendor exists (registration, phone, site); add up the related invoices and check whether they belong to one purchase; trace the payment to the bank statement and confirm goods or services were received.

### Invoice 104690 - Pecos Ridge Supply Co
- **Amount:** $2,296.19, invoice INV-59202 dated 2025-09-23, paid 2025-11-13 (payment P004952)
- **Scores:** anomaly rank 254 of 5781; supervised probability 1.00; SQL rules hit: Split under limit; Vendor = employee
- **Why it stands out:** The vendor's bank account or street address matches an employee record; it is 92% of the approver's limit, with 1 other invoice(s) from this vendor approved by the same person within a week.
- **Suggested next steps:** Pull the vendor setup form and who approved it; confirm the vendor exists (registration, phone, site); add up the related invoices and check whether they belong to one purchase; trace the payment to the bank statement and confirm goods or services were received.

### Invoice 102085 - Big Thicket Freight Corp
- **Amount:** $65.03, invoice 36529 dated 2025-04-25, paid 2025-05-03 (payment P001654)
- **Scores:** anomaly rank 7 of 5781; supervised probability 0.99; SQL rules hit: Weekend/holiday
- **Why it stands out:** It was posted on a Saturday, outside the Tuesday/Thursday check run; the amount is 0.2x this vendor's usual invoice.
- **Suggested next steps:** Check the system log for who released the payment and from where; trace the payment to the bank statement and confirm goods or services were received.

### Invoice 101349 - Piney Woods Tool & Die LP
- **Amount:** $34,018.34, invoice 13254 dated 2025-03-14, paid 2025-03-15 (payment P000746)
- **Scores:** anomaly rank 33 of 5781; supervised probability 1.00; SQL rules hit: Weekend/holiday
- **Why it stands out:** It was posted on a Saturday, outside the Tuesday/Thursday check run; the amount is 12.5x this vendor's usual invoice.
- **Suggested next steps:** Check the system log for who released the payment and from where; trace the payment to the bank statement and confirm goods or services were received.

### Invoice 105429 - Marrow & Teague Legal LLP
- **Amount:** $5,000.00, invoice INV-22901 dated 2025-11-03, paid 2025-12-04 (payment P005423)
- **Scores:** anomaly rank 69 of 5781; supervised probability 0.22; SQL rules hit: none
- **Why it stands out:** The amount is an exact multiple of $1,000; but this vendor is paid the same amount in 11 different months, which points to a fixed-fee contract; confirm the contract and clear it.
- **Suggested next steps:** Trace the payment to the bank statement and confirm goods or services were received.

### Invoice 102720 - Marrow & Teague Legal LLP
- **Amount:** $5,000.00, invoice INV-22766 dated 2025-06-02, paid 2025-07-03 (payment P002723)
- **Scores:** anomaly rank 70 of 5781; supervised probability 0.18; SQL rules hit: none
- **Why it stands out:** The amount is an exact multiple of $1,000; but this vendor is paid the same amount in 11 different months, which points to a fixed-fee contract; confirm the contract and clear it.
- **Suggested next steps:** Trace the payment to the bank statement and confirm goods or services were received.

### Invoice 101087 - Marrow & Teague Legal LLP
- **Amount:** $5,000.00, invoice INV-22676 dated 2025-03-03, paid 2025-04-03 (payment P001093)
- **Scores:** anomaly rank 71 of 5781; supervised probability 0.18; SQL rules hit: none
- **Why it stands out:** The amount is an exact multiple of $1,000; but this vendor is paid the same amount in 11 different months, which points to a fixed-fee contract; confirm the contract and clear it.
- **Suggested next steps:** Trace the payment to the bank statement and confirm goods or services were received.

