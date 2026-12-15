from rest_framework import serializers

from reviews.models import Review


# Input {rate, comment?} and output {id, user_name, rate, comment, created_at}.
# (= AY Shop's ReviewRequest + ReviewResponse in one class.)
# The product comes from the URL and the user from the token, so neither is a field here.
class ReviewSerializer(serializers.ModelSerializer):
    # The model's validators already give min_value/max_value; written out so the 1-5 rule
    # is visible where the input is checked. IntegerField refuses 4.5 and "five" with a 400.
    rate = serializers.IntegerField(min_value=1, max_value=5)
    # The list is public: show a name, never the email.
    user_name = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ['id', 'user_name', 'rate', 'comment', 'created_at']
        read_only_fields = ['id', 'created_at']

    # The "-> str" type hint tells the docs generator what this field holds.
    def get_user_name(self, review) -> str:
        return review.user.full_name or review.user.username
