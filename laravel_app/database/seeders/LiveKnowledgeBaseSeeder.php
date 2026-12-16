<?php

namespace Database\Seeders;

use Illuminate\Database\Seeder;
use App\Models\KnowledgeBase;

class LiveKnowledgeBaseSeeder extends Seeder
{
    public function run(): void
    {
        // Remove stale duplicate/fragmented rows from earlier manual uploads
        KnowledgeBase::whereIn('question', [
            'Customers Say\'s Any Old Model',
            'Yeah, I think roughly 6 to 8 months.',
            'I don\'t want to keep that cellphone.',
            'What if I am moving out of Canada after 1 year?',
        ])->delete();

        $items = [
            [
                'question' => 'Why its Sounds good to be true?',
                'answer'   => 'In the last 3 to 4 weeks, we got a lot of complaints regarding a high billing issue and bad services, and most of the customers are leaving us
So that\'s why Telus has decided to drop down your monthly Telus bills and offer you this deal so you can stay connected with us.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'where from you got my number??',
                'answer'   => 'i got your number from our account department for this deal.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'which phones do you offer??',
                'answer'   => 'On that deal we offer you brand new Apple iPhone 18 Pro  and Samsung S26  Ultra.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I am already in contract how it going to be work?',
                'answer'   => 'So can you let me know do you want to keep your existing cellphone or do you want to trade in?',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'If customer want to keep the cell phone not to trade the cell phone And if Customer want to trade the phone',
                'answer'   => 'Okay, you can keep that cell phone from our side as a loyalty gift, as it is our old and good customer. And if you want to trade the phone, then it\'s ok what kind of cell phone you are using right now, so I will let you know the process of trade-in. Firstly, we will give you a new cell phone with a 30-day free trial, and after 30 days, once you have transferred all your data from the old cellphone to a new one, then you have to go to a Telus store and just say you want to trade in your old cell phone, and then they will give you the money back for that cell phone, or if your cellphone\'s condition is odd, then at that time they will let you know the price for that cell phone',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Can I get email or text for that',
                'answer'   => 'Yes, you can get an email as well, but how about that if I can say you can see the price of the cell phone or this promotion in your Telus app or online account? That\'s going to be a more secure way, like you can see all the details on the official Telus site.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'If you are calling from telus why it doesnt it shows telus on your number?',
                'answer'   => 'I am from the sales and promotions team, and it\'s a sales number. If you want to verify, you can write down my employee ID',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'If you are calling from telus you should have my information on my file or Account',
                'answer'   => 'I am from the sales and promotions team, and your personal information is in the accounts department, and it\'s confidential, which does not allow us to confirm you. We just confirmed from the customer side just to double-check. You gave us the right information.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'If the promotion is available on Telus app or website I will check it by myself',
                'answer'   => 'Yes, it\'s available on the web, but you will need my guidance. I will guide you perfectly through the steps and won\'t want to waste much of your time.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not with TELUS, so why are you calling me?',
                'answer'   => 'Okay, if you\'re not with Telus, which service provider are you currently using? This is a limited-time promotion, and we currently have Rogers, Fido, Telus, and Koodo included. So, which service provider are you using right now?',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not comfortable doing this over the phone, so I think I need to go to the store.',
                'answer'   => 'You can also visit the store, but first, you need to submit an application online on your own. Once you\'ve submitted the application, you can also get this promotion at the store.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'It\'s a work phone. I don\'t have a personal line with you guys.',
                'answer'   => 'Okay, so it\'s a work phone, and you don\'t have a personal line for yourself or any of your family members? If your family member has it, you can get this promotion on your family member\'s account as well. Do you have your family member\'s email or login access? so we can proceed further.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I already received this yesterday, so I\'m not interested.',
                'answer'   => 'Have you already received this promotion on your account? And which benefits have you received from the promotions department? Like, what is the amount for which you get the new phone and plan? because we have the authority to change the prices so I can put the new prices on your order. So can I transfer this call to the Promotion Department Senior Agent? He will guide you further.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not with TELUS, so why are you calling me?',
                'answer'   => 'OK So Can i Know who is your current cellphone provider.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not comfortable doing this over the phone, so I think I need to go to the store.',
                'answer'   => 'Currently this offer is not available at the store because only limited customers are able to get this deal, but you can do it by yourself over the app and the website.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'It\'s a work phone. I don\'t have a personal line with you guys.',
                'answer'   => 'So do you have any personal account with telus and koodo.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Why isn\'t the call coming from TELUS Communications. Why is it showing up as a private number?',
                'answer'   => 'Right now, we\'re calling you from the promotion department, not the billing or accounts department. This is a system-generated number. If you\'d like, I can provide you with our promotion department\'s official contact number so you can verify our information. Right down the direct line number of the promotion department, 778 557 4955, and confirm about the promotion.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I already received this yesterday, so I\'m not interested.',
                'answer'   => 'So may I know the specific reason you are not interested in getting this deal?',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not interested in changing my phone or anything. I just upgraded my plan a few days ago.',
                'answer'   => 'Basically, I am not breaking your current contract in the same contract; I am going to give you this deal. The only change is that your plan is becoming cheaper and you are going to get a new cellphone.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Where are you located?',
                'answer'   => 'We are located in TELUS Garden, 510 West Georgia Street, Vancouver, British Columbia, V6B 0M3',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not the actual account holder. My husband pays the bills, so I don\'t know what you\'re talking about.',
                'answer'   => 'Ok Mam thats fine what is the good time to call you back when your husband is available so we can call you
back.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I can do it myself. I don\'t need your help.',
                'answer'   => 'on the app and website you will see regular prices of the cellphone and the Plan so thats 
i am here work to apply discount on your order.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'If you are calling from telus you should have my information on my file',
                'answer'   => 'i  only have  Account and Billing Department access off your account for security and Privacy Purposes.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not interested in changing my phone or anything. I just upgraded my plan a few days ago.',
                'answer'   => 'Okay, so do you have any family members who would be interested in lowering their monthly bills or upgrading their cell phones to the latest models available on the market at a heavily discounted price? if you are interested I will guide you further',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Where are you located?',
                'answer'   => 'We are located The headquarters of Telus in British Columbia at 510 W Georgia St, 7th Floor, Vancouver, BC V6B 0M3, Canada',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I\'m not the actual account holder. My husband pays the bills, so I don\'t know what you\'re talking about.',
                'answer'   => 'Okay, are you the authorized person or his spouse? Because if you have access to the account or the email and phone number that is connected to this account, you can make an order on his behalf and get a new phone and plan with the new promotion prices.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'if customer is not the account holder but customer is spouse or the authorize person and he does not have a account access  like email password or the authorize number where he can get the code to submit the order?',
                'answer'   => 'Okay, so you are not the actual account holder. Could you please provide me the contact number of the account holder so I can speak with them directly? Otherwise, when will the account be available to speak with me?',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'we\'re already paying a very low price because we\'ve been loyal Koodo , Rogers, Fido or Virgin customers for a long time. We\'re currently paying just $20 with Koodo, Rogers, Fido or Virgin. Can you offer us a promotion at that price?',
                'answer'   => 'Okay, I understand. However, right now, you\'re paying $20 just for a basic plan, and you don\'t have any additional benefits on your account. With this promotion, you have an opportunity to get an amazing offer for just $45 per month. You\'ll receive unlimited calls, unlimited text messages, 150 GB of data, 1,000 international minutes, and free roaming. With these international minutes, you can call eligible international destinations without additional charges, subject to the plan\'s terms and conditions. The best part is that you can also upgrade your phone to the latest model through this promotion. After two years, the phone will be yours, and you\'ll become its owner.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Can i do it by myself.',
                'answer'   => 'Yes, you need to complete the application on your own. However, we\'re here to assist you throughout the process. I will explain how you can get this promotion and help you arrange the delivery of your new device right to your doorstep.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I don\'t need your help I am going to order by myself.',
                'answer'   => 'Absolutely, I respect your decision. However, I would love the opportunity to make your ordering experience easier and more convenient. By allowing me to assist you, I\'ll not only help you choose the right option but also save you valuable time.

If any questions come to your mind or you need clarification about anything, I\'ll be right here to guide you properly and provide answers on the spot. My goal is to make everything smooth, hassle-free, and stress-free for you.

No pressure at all! I genuinely value your time and satisfaction, and I would be delighted to assist you and earn your trust. I look forward to serving you',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Yes, where from you got my number??',
                'answer'   => 'I completely understand. Your privacy is important to us. I\'d be happy to clarify where your contact information came from. I don\'t want to give you incorrect information. My purpose is simply to introduce our current TELUS Mobility promotions.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Yes, which phones do you offer??',
                'answer'   => 'Great question! We have a variety of the latest smartphones available through TELUS, including Apple iPhones, Samsung Galaxy devices, and Google Pixel phones. We also have promotional offers on selected models, depending on availability and eligibility.

May I ask, are you more interested in an iPhone or an Android device? I\'d be happy to help you find the best option with a great promotional offer!',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'What will happen to my current contract? I\'m already paying for my phone.',
                'answer'   => 'First ask how many months remain on the current contract. If eligible, such as roughly 6 to 8 months remaining, we can waive the remaining months on the current contract and the customer can keep their current phone without paying anything extra.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'What if I move out of Canada after 1 year?',
                'answer'   => 'At that time you can contact us and return the cellphone to any carrier store or to us, and we will clear the cellphone and plan from your account.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'I bought a phone recently, or last month. How does that work?',
                'answer'   => 'Ask whether the customer wants to keep that cellphone. If they do not want to keep it, once the new phone arrives they have 3 to 4 working days to transfer all data to the new one, and then return the old cellphone to a nearby carrier store for a refund.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'What happens to my plan if I can\'t continue for the next 24 months or decide to cancel early?',
                'answer'   => 'It is a 24-month agreement, but there is no cancellation fee or penalty if you decide to cancel early—you can simply return the device with zero cancellation charges.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'Could you please provide me with your callback number? I want some time to think before making a decision.',
                'answer'   => 'You can reach us back at 778-358-4313, though please do not wait too long since this same promotional offer may not still be available tomorrow. If you have a couple of minutes, I can quickly connect you with our senior representative to lock it in.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
            [
                'question' => 'May I ask why you\'re transferring this call to your senior representative? Can\'t you handle this yourself?',
                'answer'   => 'I can only share the offer details and reserve the promotion, while my senior representative has additional authorization to assist with your account and finalize your order. I will brief them so you will not have to repeat yourself.',
                'category' => 'General',
                'added_by' => 'Team Member',
            ],
        ];

        foreach ($items as $item) {
            KnowledgeBase::updateOrCreate(
                ['question' => $item['question']],
                [
                    'answer'   => $item['answer'],
                    'category' => $item['category'],
                    'added_by' => $item['added_by'],
                ]
            );
        }
        echo "✓ Successfully seeded " . count($items) . " Knowledge Base Q&As from live site!\n";
    }
}
