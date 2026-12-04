//depth PID parameters obtained from matlab simulation: 600, 100, 120
class PID{
    private:
        float kp;
        float ki;
        float kd;
        float integral = 0;
        float past_error;
        float past_time = -1;
        float set_point;
    public:

        float max_output; //for normalization
        float anti_windup_threshold;
        PID(float Kp, float Ki, float Kd, float max_output){
            this->kp = Kp;
            this->ki = Ki;
            this->kd = Kd;
            this->max_output = max_output;
            this->anti_windup_threshold = 0.8 * this->max_output;
        }
        PID(float Kp, float Ki, float Kd, float max_output, float anti_windup_threshold){
            this->kp = Kp;
            this->ki = Ki;
            this->kd = Kd;
            this->max_output = max_output;
            this->anti_windup_threshold = anti_windup_threshold * this->max_output;
        }

        void setPoint(float set_point, bool reset_status){
            this->set_point = set_point;
            if(reset_status){
                this->integral = 0;
                this->past_time = -1;
            }
        }
        
        float loop(float depth, float curr_time){
            if(past_time < 0){
                past_time = curr_time;
                past_error = this->set_point - depth;
                return 0;
            }
            float error = this->set_point - depth;
            float delta_time = curr_time - past_time;
            float P, I, D;
            P = this->kp * error;
            this->integral += error * (delta_time);
            if(ki * this->integral > anti_windup_threshold)
                this->integral = anti_windup_threshold / ki;
            else if(ki * this->integral < -anti_windup_threshold)
                this->integral = - anti_windup_threshold / ki;
            I = this->ki * integral;
            D = this->kd * (error - past_error) / (delta_time);
            past_error = error;
            past_time = curr_time;
            float result = P + I + D;
            if (result > max_output)
                return max_output;
            else if(result < -max_output)
                return -max_output;
            return result;
        }
        float loop_normalized(float depth, float curr_time){
            return this->loop(depth, curr_time) / max_output;
        }

        
};